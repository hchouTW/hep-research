"""core/simcal/chain, the g4sim binding (simulator calibration phase 3): the node binding (Part B section 11.4
Table 1) and the candidate methods of Table 2, D75 (k_B: deterministic rerun, no event weights, G4 does not apply), the
fast_sim_envelope limit (C29, D83 (12)), the misalignment row (D86, D83 (7)), the conditions binding (D87) and the
binding cases of section 15.3.19. Each negative test has a positive control (the valid fixture, simcal_g4sim_
fixtures, derives a candidate for every parameter)."""
from __future__ import annotations

import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import simcal_g4sim_fixtures as G  # noqa: E402
from core.simcal import chain  # noqa: E402
from core.simcal import contract as cc  # noqa: E402

PAR = {p["name"]: i for i, p in enumerate(G.contract()["parameters"])}


def derive(c=None, p=None):
    return chain.candidate_methods(c or G.contract(), p or G.plan())


def methods(r, name):
    return [e["method"] for e in r["parameters"][name]]


def codes(r):
    return {f["code"] for f in r["findings"]}


def rebind(c, name, document, pointer):
    c["parameters"][PAR[name]]["bindings"] = [{"document": document, "pointer": pointer}]
    return c


class Table2(unittest.TestCase):
    def test_every_row_of_the_fixture(self):
        r = derive()
        self.assertEqual((r["status"], r["findings"], r["without_candidate"]), ("ok", [], []))
        self.assertEqual(methods(r, "beam_energy"), ["analytic-reweighting"])
        for name in ("wrap_thickness", "cut"):
            self.assertEqual(methods(r, name), ["resimulation", "surrogate-model"])
        for name in ("birks", "light_yield", "gain", "threshold_0", "reco_offset"):
            self.assertEqual(methods(r, name), ["rerun"], name)
        self.assertIn("conditions side table", r["parameters"]["threshold_0"][0]["form"])

    def test_d75_birks_is_a_deterministic_rerun(self):
        """k_B: rerun from edep_by_dedx_class, no event weights, so G4 does not apply (D75)."""
        e = derive()["parameters"]["birks"][0]
        self.assertEqual((e["method"], e["tier"], e["event_weights"]), ("rerun", "medium", False))
        self.assertTrue(derive()["parameters"]["beam_energy"][0]["event_weights"])   # control: reweighting does
        p = G.plan()
        p["node_binding"]["nodes"]["transport"]["stored"].remove("edep_by_dedx_class")
        self.assertEqual(methods(derive(p=p), "birks"), [])

    def test_light_yield_only_and_poisson_interval_adds_reweighting(self):
        p = G.plan()
        p["node_binding"]["nodes"]["quanta"]["poisson_interval_only"] = True
        self.assertEqual(methods(derive(p=p), "light_yield"), ["analytic-reweighting", "rerun"])
        c = rebind(G.contract(), "light_yield", "response-pipeline", "/stages/0/parameters/resolution_scale/value")
        self.assertEqual(methods(derive(c, p), "light_yield"), ["rerun"])           # r changes: no reweighting

    def test_15_3_19_moments_only_is_infeasible(self):
        """A node to be reweighted recorded only as moments: decided infeasible (section 6.1)."""
        p = G.plan()
        p["node_binding"]["nodes"]["source"]["recording"] = "moments"
        r = derive(p=p)
        self.assertEqual(methods(r, "beam_energy"), [])
        self.assertIn("moments", r["excluded"]["beam_energy"][0]["reason"])
        self.assertIn("beam_energy", r["without_candidate"])
        p["node_binding"]["nodes"]["transport"]["recording"] = "moments"
        self.assertEqual(methods(derive(p=p), "birks"), [])
        self.assertEqual(methods(derive(p=p), "wrap_thickness"), ["resimulation", "surrogate-model"])

    def test_fast_sim_envelope(self):
        """C29, D83 (12): no Birks, scintillation or LY calibration on a volume inside a fast_sim_envelope."""
        p = G.plan()
        p["node_binding"]["fast_sim_envelope"] = {"materials": ["FR4"], "stages": ["scintillation"]}
        r = derive(p=p)
        self.assertEqual((methods(r, "birks"), methods(r, "light_yield")), ([], []))
        self.assertIn("fast_sim_envelope", r["excluded"]["birks"][0]["reason"])
        self.assertEqual(methods(r, "wrap_thickness"), ["resimulation", "surrogate-model"])

    def test_response_reweighting_needs_both_handoffs(self):
        c = G.contract()
        c["parameters"].append(G.parameter("noise", "theta", "electronics", "response-pipeline",
                                           "/stages/3/parameters/noise_sigma/value"))
        p = G.plan()
        p["node_binding"]["nodes"]["electronics"]["distribution"] = "poisson"
        self.assertEqual(methods(derive(c, p), "noise"), ["rerun"])
        p["node_binding"]["nodes"]["electronics"]["stored"] += ["handoff_inputs", "handoff_outputs"]
        self.assertEqual(methods(derive(c, p), "noise"), ["analytic-reweighting", "rerun"])
        p["node_binding"]["nodes"]["sensor"]["stored"] += ["handoff_inputs"]      # nothing before stage 3
        self.assertIn("binding.no_handoff", codes(derive(c, p)))


class Refusals(unittest.TestCase):
    def assert_refused(self, c, code, p=None):
        r = derive(c, p)
        self.assertEqual(r["status"], "failed")
        self.assertIn(code, codes(r))
        return r

    def test_light_yield_bound_to_the_detector_spec(self):
        c = rebind(G.contract(), "light_yield", "detector-spec", "/materials/FR4/scintillation/yield_per_MeV")
        self.assert_refused(c, "binding.not_in_table_2")
        self.assertIn("binding.not_in_table_2", {f["code"] for f in cc.check(c, G.F.releases())["findings"]})

    def test_discrete_model_seeds_and_run_block(self):
        for document, pointer in (("run-card", "/physics/reference_list"), ("run-card", "/physics/fast_sim/model"),
                                  ("run-card", "/physics/xtr/0/radiator_class"), ("run-card", "/physics/pai/0/model"),
                                  ("run-card", "/physics/optical/cerenkov"), ("run-card", "/physics/decay/mode"),
                                  ("run-card", "/run/events"), ("response-pipeline", "/run_seed"),
                                  ("condition-snapshot", "/iovs/0/rows/0/dead"),
                                  ("condition-snapshot", "/iovs/0/rows/0/temperature_K"),
                                  ("alignment-overlay", "/shifts/0/copy_number"),
                                  ("simulation-request", "/scorers/0/quantity")):
            with self.subTest(pointer):
                self.assert_refused(rebind(G.contract(), "cut", document, pointer), "binding.not_in_table_2")

    def test_unbound_theta(self):
        c = G.contract()
        c["parameters"][PAR["cut"]]["bindings"] = []
        self.assert_refused(c, "binding.unbound")

    def test_d87_theta_on_snapshot_is_piecewise_independent(self):
        c = G.contract()
        c["parameters"][PAR["threshold_0"]]["index"]["conditioning"] = "constant"
        self.assert_refused(c, "binding.conditions_structure")

    def test_table1_kernel_property(self):
        p = G.plan()
        p["node_binding"]["nodes"]["source"]["table1"] = "1"        # the source node is a density, not a black box
        self.assert_refused(None, "binding.kernel_property", p)
        p["node_binding"]["nodes"]["source"]["table1"] = "9"
        self.assert_refused(None, "binding.table1", p)

    def test_15_3_19_known_photon_count_between_light_collection_and_pde(self):
        c = G.contract()
        c["references"].append({"id": "light_source", "type": "mid-chain-injection",
                                "edge": {"from": "collection", "to": "pde"}, "observation": "module",
                                "conversion": {"relation": "known photon count", "parameters": []}})
        self.assert_refused(c, "binding.injection_light_pde")
        p = G.plan()
        p["node_binding"]["pde_split"] = True                     # the PDE split of section 6.7 (checked there)
        self.assertNotIn("binding.injection_light_pde", codes(derive(c, p)))

    def test_single_photoelectron_injection(self):
        c = G.contract()
        c["references"].append({"id": "spe", "type": "mid-chain-injection", "edge": {"from": "pde", "to": "sensor"},
                                "observation": "module", "conversion": {"relation": "spe charge", "parameters": []}})
        self.assert_refused(c, "binding.injection_single_pe")

    def test_a58_every_injection_into_the_sensor_row_is_refused(self):
        """A58 (issue H-SIMCAL-4B-SINGLE-PE): no hand-off exists before or inside response stage 3 (Part B section
        11.4, section 19 C5), so a mid-chain injection into a row-4b node is refused from every source row: 0, 1
        (also with the PDE split and sensor efficiency 1), 4b and the backward edges; 2, 3 and 4a -> 4b stay
        refused; 4b -> 5e (the 3->4 hand-off) stays legal."""
        c = G.contract()
        c["stage_graph"]["nodes"].append({"id": "sensor_b", "kernel": "density", "kind": "stage"})
        p = G.plan()
        p["node_binding"]["nodes"]["sensor_b"] = dict(p["node_binding"]["nodes"]["sensor"])
        pairs = [(a, "sensor") for a in ("source", "transport", "quanta", "collection", "pde", "sensor_b",
                                          "electronics", "readout", "reco")] + [("sensor", "electronics")]
        c["references"] = [{"id": f"r{i}", "type": "mid-chain-injection", "edge": {"from": a, "to": b},
                            "observation": "module"} for i, (a, b) in enumerate(pairs)]

        def single_pe(contract, plan):
            return {f["path"] for f in chain.g4sim_findings(contract, plan)
                    if f["code"] == "binding.injection_single_pe"}
        want = {f"$.references[{i}]" for i, (_, b) in enumerate(pairs) if b == "sensor"}
        self.assertEqual(single_pe(c, p), want)
        p["node_binding"]["pde_split"] = True                     # the A44 Q3 conditions do not admit 1 -> 4b
        p["node_binding"]["sensor_efficiency"] = {"pc": ["1"]}
        c["pde_split"] = {"parameters": [], "sensor_surfaces": ["pc"], "model": "scale"}
        self.assertEqual(single_pe(c, p), want)
        self.assertNotIn(f"$.references[{len(pairs) - 1}]", single_pe(c, p))   # control: 4b -> 5e

    def test_a58_injection_from_an_unbound_source_into_the_sensor_row_is_refused(self):
        """A58 refuses on the target row alone: a source node the plan does not bind (no node_binding entry, so no
        Table 1 row) -> sensor (row 4b) is refused as well (SFA-2026-065 trigger; review V-H-SIMCAL-4B round 2,
        N1)."""
        c = G.contract()
        c["stage_graph"]["nodes"].append({"id": "unbound_src", "kernel": "density", "kind": "stage"})
        p = G.plan()
        self.assertNotIn("unbound_src", p["node_binding"]["nodes"])
        c["references"] = [{"id": "r0", "type": "mid-chain-injection", "edge": {"from": "unbound_src", "to": "sensor"},
                            "observation": "module"}]
        self.assertIn("$.references[0]", {f["path"] for f in chain.g4sim_findings(c, p)
                                          if f["code"] == "binding.injection_single_pe"})

    def test_a58_rich_radiator_to_sensor_is_refused(self):
        """The RICH binding example (full optical tracking): a single-photoelectron reference on its radiator
        (row 1) -> sensor (row 4b) edge is refused (A58); the example as shipped has no finding (control)."""
        d = json.loads((ROOT / "skills/hep-detector/assets/simulation-calibration/rich.binding.example.json")
                       .read_text())
        c, p = copy.deepcopy(d["contract_fragment"]), d["plan"]
        self.assertNotIn("binding.injection_single_pe", {f["code"] for f in chain.g4sim_findings(c, p)})
        c.setdefault("references", []).append({"id": "spe", "type": "mid-chain-injection",
                                               "edge": {"from": "radiator", "to": "sensor"}, "observation": "ring"})
        self.assertIn("binding.injection_single_pe", {f["code"] for f in chain.g4sim_findings(c, p)})

    def test_a66_injection_into_node5_only_on_the_hand_offs(self):
        """A66 Q1 (issue H-SIMCAL-EDGES): the only stage hand-offs are 3->4 and 4->5 (Part B line 2802, section 19
        C5), rows 4b -> 5e and 5e -> 5r. Every other mid-chain injection into electronics (5e) or readout (5r) is
        refused: from rows 0, 1, 2, 3, 4a, the same row, and the backward edges; the two hand-offs stay legal and get
        no injection finding at all (controls)."""
        c = G.contract()
        into_e = [(a, "electronics") for a in ("source", "transport", "quanta", "collection", "pde", "electronics",
                                               "readout", "reco")]
        into_r = [(a, "readout") for a in ("source", "transport", "quanta", "collection", "pde", "sensor", "readout",
                                           "reco")]
        legal = [("sensor", "electronics"), ("electronics", "readout")]
        pairs = into_e + into_r + legal
        c["references"] = [{"id": f"r{i}", "type": "mid-chain-injection", "edge": {"from": a, "to": b},
                            "observation": "module"} for i, (a, b) in enumerate(pairs)]
        found = chain.g4sim_findings(c, G.plan())
        got = {f["path"] for f in found if f["code"] == "binding.injection_without_handoff"}
        self.assertEqual(got, {f"$.references[{i}]" for i in range(len(into_e) + len(into_r))})
        for i in range(len(pairs) - len(legal), len(pairs)):
            self.assertEqual([f for f in found if f["path"] == f"$.references[{i}]"], [], pairs[i])
        p = G.plan()
        p["node_binding"]["pde_split"] = True                     # the PDE split does not open an edge into node 5
        c["pde_split"] = {"parameters": [], "sensor_surfaces": ["pc"], "model": "scale"}
        self.assertEqual({f["path"] for f in chain.g4sim_findings(c, p)
                          if f["code"] == "binding.injection_without_handoff"}, got)

    def test_a66_same_row_between_distinct_nodes_is_refused(self):
        """A66 Q1, 5e -> 5e and 5r -> 5r between two distinct nodes bound to the same row (the form a plan can
        declare; self-loops do not pass check_graph): refused. A second 5e and a second 5r node on the hand-offs,
        4b -> 5e and 5e -> 5r, stay legal (controls; review V-H-SIMCAL-EDGES r1 F1)."""
        c = G.contract()
        p = G.plan()
        for nid, like in (("electronics_b", "electronics"), ("readout_b", "readout")):
            c["stage_graph"]["nodes"].append({"id": nid, "kernel": "density", "kind": "stage"})
            p["node_binding"]["nodes"][nid] = dict(p["node_binding"]["nodes"][like])
        refused = [("electronics", "electronics_b"), ("electronics_b", "electronics"), ("readout", "readout_b"),
                   ("readout_b", "readout")]
        legal = [("sensor", "electronics_b"), ("electronics_b", "readout_b"), ("electronics_b", "readout")]
        pairs = refused + legal
        c["references"] = [{"id": f"r{i}", "type": "mid-chain-injection", "edge": {"from": a, "to": b},
                            "observation": "module"} for i, (a, b) in enumerate(pairs)]
        found = chain.g4sim_findings(c, p)
        self.assertEqual({f["path"] for f in found if f["code"] == "binding.injection_without_handoff"},
                         {f"$.references[{i}]" for i in range(len(refused))})
        for i in range(len(refused), len(pairs)):
            self.assertEqual([f for f in found if f["path"] == f"$.references[{i}]"], [], pairs[i])

    def test_a66_tracker_test_pulse_stays_legal(self):
        """The tracker binding example: the canonical test pulse preamp (4b) -> electronics (5e) and electronics ->
        hits (5e -> 5r) get no finding; sharing (3) -> electronics skips stage 3's sensor and is refused (A66 Q1)."""
        d = json.loads((ROOT / "skills/hep-detector/assets/simulation-calibration/tracker.binding.example.json")
                       .read_text())
        c, p = copy.deepcopy(d["contract_fragment"]), d["plan"]
        base = chain.g4sim_findings(c, p)
        refs = c.setdefault("references", [])
        k = len(refs)
        for a, b in (("preamp", "electronics"), ("electronics", "hits"), ("sharing", "electronics")):
            refs.append({"id": f"inj_{a}", "type": "mid-chain-injection", "edge": {"from": a, "to": b},
                         "observation": "hits"})
        added = [f for f in chain.g4sim_findings(c, p) if f not in base]
        self.assertEqual([(f["code"], f["path"]) for f in added],
                         [("binding.injection_without_handoff", f"$.references[{k + 2}]")])

    def test_a66_unbound_endpoint_is_refused(self):
        """A66 Q2: a mid-chain injection whose from or to node has no Table 1 row (no node_binding entry, an entry
        without table1, or a table1 that is not a row) gets binding.injection_node_unbound, whatever the node kind
        (stage, observation, comparison: review V-H-SIMCAL-EDGES r1 F2); a bound pair does not (control)."""
        c = G.contract()
        for nid, kind in (("free", "stage"), ("notable", "stage"), ("bad", "stage"), ("obs", "observation"),
                          ("cmp", "comparison")):
            c["stage_graph"]["nodes"].append({"id": nid, "kernel": "density", "kind": kind})
        p = G.plan()
        p["node_binding"]["nodes"]["notable"] = {"recording": "column", "stored": ["hits"]}
        p["node_binding"]["nodes"]["bad"] = {"table1": "9", "recording": "column", "stored": ["hits"]}
        pairs = [("free", "collection"), ("collection", "free"), ("notable", "pde"), ("pde", "bad"),
                 ("sensor", "obs"), ("cmp", "collection"), ("free", "free"), ("quanta", "collection")]
        c["references"] = [{"id": f"r{i}", "type": "mid-chain-injection", "edge": {"from": a, "to": b},
                            "observation": "module"} for i, (a, b) in enumerate(pairs)]
        got = {f["path"] for f in chain.g4sim_findings(c, p) if f["code"] == "binding.injection_node_unbound"}
        self.assertEqual(got, {f"$.references[{i}]" for i in range(len(pairs) - 1)})

    def test_a66_rich_sensor_binding_removed_is_refused(self):
        """Review V-H-SIMCAL-4B round 2 N3: the RICH binding example with the sensor's node_binding entry removed and
        a radiator -> sensor injection: the sensor has no Table 1 row, so A58 cannot see the 4b target; A66 Q2 refuses
        the reference. Controls: the example as shipped, and radiator -> sensor with the sensor bound, get no
        binding.injection_node_unbound."""
        d = json.loads((ROOT / "skills/hep-detector/assets/simulation-calibration/rich.binding.example.json")
                       .read_text())
        c, p = copy.deepcopy(d["contract_fragment"]), copy.deepcopy(d["plan"])

        def unbound(contract, plan):
            return {f["path"] for f in chain.g4sim_findings(contract, plan)
                    if f["code"] == "binding.injection_node_unbound"}
        self.assertEqual(unbound(c, p), set())
        refs = c.setdefault("references", [])
        refs.append({"id": "spe", "type": "mid-chain-injection", "edge": {"from": "radiator", "to": "sensor"},
                     "observation": "ring"})
        self.assertEqual(unbound(c, p), set())
        del p["node_binding"]["nodes"]["sensor"]
        self.assertEqual(unbound(c, p), {f"$.references[{len(refs) - 1}]"})

    def test_a66_shipped_binding_examples_unchanged(self):
        """No hep-detector binding example gets either A66 finding (control: their references are not mid-chain
        injections, and their unbound nodes are observation or comparison nodes)."""
        for f in sorted((ROOT / "skills/hep-detector/assets/simulation-calibration").glob("*.binding.example.json")):
            d = json.loads(f.read_text())
            codes_ = {x["code"] for x in chain.g4sim_findings(copy.deepcopy(d["contract_fragment"]), d["plan"])}
            with self.subTest(f.name):
                self.assertFalse(codes_ & {"binding.injection_without_handoff", "binding.injection_node_unbound"})

    def test_misalignment(self):
        """D86 and D83 (7): an overlay at every design point, the nominal included; a misaligned geometry has no
        recorded run, so it is refused."""
        c = G.contract()
        c["parameters"].append(G.parameter("shift_x", "theta", "transport", "alignment-overlay",
                                           "/shifts/0/delta_mm/0"))
        r = self.assert_refused(c, "binding.misalignment_no_recorded_run")
        self.assertIn("binding.overlay_every_point", codes(r))
        self.assertEqual(methods(r, "shift_x"), [])
        p = G.plan()
        p["design_points"] = [{"overlay": "nominal-zero-shift.json"}, {"overlay": "dx-0.05.json"}]
        self.assertNotIn("binding.overlay_every_point", codes(derive(c, p)))
        self.assertEqual(derive(None, p)["status"], "ok")             # control: no alignment parameter

    def test_pde_split_parameter_needs_its_declaration(self):
        """An evaluator binding is the PDE split of section 6.7 (core/simcal/pde_split, WP-E): without the
        contract's pde_split it has no candidate; with it, re-digitization (control)."""
        c = G.contract()
        c["parameters"].append(G.parameter("pde", "theta", "pde", "evaluator", "/pde"))
        r = derive(c)
        self.assertEqual((r["status"], r["without_candidate"]), ("failed", ["pde"]))
        c["pde_split"] = {"parameters": ["pde"], "model": "scale", "sensor_surfaces": ["photocathode"]}
        self.assertEqual(methods(derive(c), "pde"), ["rerun"])

    def test_non_g4sim_contract_unchanged(self):
        d = G.F.toy()
        self.assertEqual(chain.candidate_methods(d["contract"], d["plan"])["status"], "ok")
        self.assertEqual(chain.binding_findings(d["contract"]), [])
        c = copy.deepcopy(G.contract())
        self.assertEqual(chain.binding_findings(c), [])


if __name__ == "__main__":
    unittest.main()

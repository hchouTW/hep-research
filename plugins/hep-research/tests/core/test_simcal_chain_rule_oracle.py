"""Exhaustive oracles for the A44 checker questions Q1-Q3 of core/simcal/chain.py g4sim_findings (sci-fixes
SIMCAL-CHAIN-BINDING-PARAMETER-NOT-READ, SIMCAL-CHAIN-INJECTION-BEFORE-STAGE3, SIMCAL-CHAIN-OPTICAL-PDE-EFFICIENCY-ONE).

Every finding g4sim_findings returns for Q1-Q3 is compared, over a stated finite domain, with a reference rule written
here from simulator-calibration Part B section 11.4 (Table 1, the "Position of the PDE and the injection-point split"
paragraphs, Table 2) and the author's decision A44. The reference rules do not import or read core/simcal/chain.py
(not its STAGE_READS, TABLE1, regular expressions or helpers); chain is imported only to call g4sim_findings.

Q1 (which stage parameters g4sim's digitization reads) is decided by running the digitization itself: a parameter
name is read from a stage when changing its value in a response-pipeline/1 document changes the output of
core.simulation.digitize.digitize on the g4sim-digi-job/1 that design_g4sim.job_from_documents builds from that
document (SYNTHETIC: 2 channels, a uniform efficiency map, 24 bins over 12 events). Stage classes (Table 1): row 4b is
the `sensor` stage (response stage 3); a row-2 node with stage `scintillation` is the scintillation stage; every other
row is not judged (row 5e passes any parameter to an external program, A44). A binding is refused when the parameter's
role is theta or phi, its document is response-pipeline, its pointer is /stages/<n>/parameters/<name>/value, all of
its nodes are of one judged stage class, and <name> is not read by that stage.
Q2 (no stage hand-off before response stage 3: section 11.4 and section 19): a mid-chain injection on an edge between
two nodes is refused when it feeds a row-3 node (response stage 2: drawn with stage 1 from one sub-stream), or a
row-4a node from anything other than row 3 (the 3/4a edge of the PDE split, judged by its own rule) or row 1 (the
full optical tracking path, Q3). Feeding row 2 (the hit file is response stage 1's input) is not refused here.
Q3 (full optical tracking path): a mid-chain injection from row 1 into row 4a is refused unless the PDE split is
declared (plan node_binding.pde_split and contract pde_split.sensor_surfaces non-empty) and the plan states every
declared sensor surface's efficiency as a non-empty list of values each exactly 1 (exact rational comparison).
Other edge forms (not exactly {from, to}) and other reference types are never refused by Q2 or Q3.
Into row 4b (A58, issue H-SIMCAL-4B-SINGLE-PE; sci-fix SIMCAL-CHAIN-INJECTION-INTO-SENSOR): no hand-off exists before
or inside response stage 3 (section 11.4, section 19 C5), so a mid-chain injection on an edge exactly {from, to} into a
row-4b node is refused from every source row, whatever the PDE split or the stated sensor efficiency; nothing else
gets binding.injection_single_pe.
"""
import copy
import itertools
import sys
import unittest
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from core.simcal import chain, design_g4sim  # noqa: E402
from core.simulation import digitize  # noqa: E402

# ----------------------------------------------------------------------------------------- domain (stated, finite)
# node id -> (Table 1 row, stage of a row-2 node)
NODES = {"n0": ("0", None), "n1": ("1", None), "n1b": ("1", None), "n2s": ("2", "scintillation"),
         "n2i": ("2", "ionisation"), "n2": ("2", None), "n3": ("3", None), "n4a": ("4a", None), "n4b": ("4b", None),
         "n4b2": ("4b", None), "n5e": ("5e", None), "n5r": ("5r", None), "n67": ("6-7", None)}
SCINT = {"light_yield_per_MeV": 60.0, "resolution_scale": 1.2, "yield_relative_width": 0.1, "decay_ns": 2.5,
         "rise_ns": 0.5, "transit_ns": 1.5}
SENSOR = {"gain": 1.0e6, "excess_noise": 1.1, "dark_rate_per_ns": 0.02, "gate_ns": 100.0}
ELECTRONICS = {"noise_sigma": 2.0e4, "threshold": 1.0e5, "lsb": 1.0e4, "bits": 16}
NAMES = sorted(set(SCINT) | set(SENSOR) | set(ELECTRONICS) |
               {"saturation_pixels", "pde", "crosstalk", "w_value_eV", "fano", "no_such_parameter"})
ROLES = ("theta", "phi", "psi")
DOCUMENTS = ("response-pipeline", "detector-spec")
POINTERS = ("/stages/0/parameters/{}/value", "/stages/12/parameters/{}/value", "/stages/0/parameters/{}/uncertainty",
            "/stages/x/parameters/{}/value", "/stages/0/parameters/{}")
SURFACES = ([], ["pc"], ["pc", "win"])
EFFICIENCIES = (None, "1", {}, {"pc": []}, {"pc": ["1"]}, {"pc": ["1", "1.0"]}, {"pc": [1]}, {"pc": ["0.25"]},
                {"pc": ["1", "0.25"]}, {"pc": ["x"]}, {"pc": "1"}, {"pc": ["1"], "win": ["1"]},
                {"pc": ["1"], "win": ["0.9"]})
REF_TYPES = ("mid-chain-injection", "known-input")


# ------------------------------------------------------------------- Q1 oracle: what the digitization actually reads
def _pipeline(scint, sensor):
    return {"schema": "response-pipeline/1", "stages": [
        {"name": "scint", "kind": "scintillation", "parameters": {k: {"value": v} for k, v in scint.items()}},
        {"name": "sipm", "kind": "sensor", "parameters": {k: {"value": v} for k, v in sensor.items()}},
        {"name": "adc", "kind": "electronics", "parameters": {k: {"value": v} for k, v in ELECTRONICS.items()}}]}


MAP = {"form": {"kind": "uniform", "value": [0.2, 0.3]}, "channels": ["c0", "c1"]}
ROWS = [(e, 1, b, 2.0 + 0.5 * b, 0.3, 4) for e in range(12) for b in (0, 1)]


def _digitized(scint, sensor):
    try:
        job = design_g4sim.job_from_documents(_pipeline(scint, sensor), MAP, "r", [0, 1], 7)
        return digitize.digitize(job, ROWS)
    except Exception as exc:          # a refused document is an output too
        return ("refused", type(exc).__name__, str(exc))


def _changed(value):
    return value + 3 if isinstance(value, int) else value * 2.0


def read_by_digitization():
    """{stage class: set of names whose value changes the digitization} over NAMES."""
    out = {"sensor": set(), "scintillation": set()}
    for name in NAMES:
        for cls, base in (("scintillation", SCINT), ("sensor", SENSOR)):
            stage = dict(base)
            stage.setdefault(name, 1.0)
            other = dict(stage, **{name: _changed(stage[name])})
            pair = (stage, SENSOR) if cls == "scintillation" else (SCINT, stage)
            moved = (other, SENSOR) if cls == "scintillation" else (SCINT, other)
            if _digitized(*pair) != _digitized(*moved):
                out[cls].add(name)
    return out


def stage_class(node):
    row, stage = NODES[node]
    if row == "4b":
        return "sensor"
    if row == "2" and stage == "scintillation":
        return "scintillation"
    return None


def pipeline_value_name(pointer):
    parts = pointer.split("/")
    if len(parts) == 6 and parts[0] == "" and parts[1] == "stages" and parts[2].isdigit() and parts[3] == "parameters" \
            and parts[4] and parts[5] == "value":
        return parts[4]
    return None


def q1_refused(par, reads):
    if par["role"] not in ("theta", "phi"):
        return []
    classes = {stage_class(n) for n in par["nodes"]}
    if len(classes) != 1 or None in classes:
        return []
    cls = classes.pop()
    out = []
    for j, b in enumerate(par["bindings"]):
        name = pipeline_value_name(b["pointer"]) if b["document"] == "response-pipeline" else None
        if name is not None and name not in reads[cls]:
            out.append(j)
    return out


# --------------------------------------------------------------------------------------- Q2 and Q3 reference rules
def q2_refused(ref):
    e = ref["edge"]
    if ref["type"] != "mid-chain-injection" or set(e) != {"from", "to"}:
        return False
    a, b = NODES[e["from"]][0], NODES[e["to"]][0]
    return b == "3" or (b == "4a" and a not in ("3", "1"))


def _exactly_one(v):
    try:
        return Fraction(str(v)) == 1
    except (ValueError, ZeroDivisionError):
        return False


def q3_refused(ref, split, surfaces, efficiency):
    e = ref["edge"]
    if ref["type"] != "mid-chain-injection" or set(e) != {"from", "to"}:
        return False
    if (NODES[e["from"]][0], NODES[e["to"]][0]) != ("1", "4a"):
        return False
    if not (split and surfaces):
        return True
    stated = efficiency if isinstance(efficiency, dict) else {}
    return not all(isinstance(stated.get(s), list) and stated[s] and all(_exactly_one(v) for v in stated[s])
                   for s in surfaces)


def into_sensor_refused(ref):
    e = ref["edge"]
    return ref["type"] == "mid-chain-injection" and set(e) == {"from", "to"} and NODES[e["to"]][0] == "4b"


# ---------------------------------------------------------------------------------------------- documents
def documents(parameters=(), references=(), split=False, surfaces=None, efficiency=None):
    contract = {"simulator": "g4sim",
                "stage_graph": {"nodes": [{"id": n, "kind": "stage", "kernel": "density"} for n in NODES], "edges": []},
                "parameters": list(parameters), "references": list(references)}
    if surfaces is not None:
        contract["pde_split"] = {"parameters": [], "sensor_surfaces": list(surfaces), "model": "scale"}
    nodes = {}
    for n, (row, stage) in NODES.items():
        nodes[n] = {"table1": row, "recording": "column", "stored": ["hits"]}
        if stage:
            nodes[n]["stage"] = stage
    plan = {"schema": "simcal-plan/1", "kernels": {}, "node_binding": {"nodes": nodes, "pde_split": split},
            "design_points": [{"theta": {}}]}
    if efficiency is not None:
        plan["node_binding"]["sensor_efficiency"] = copy.deepcopy(efficiency)
    return contract, plan


def flagged(findings, code, prefix):
    out = set()
    for f in findings:
        if f["code"] == code and f["path"].startswith(prefix):
            out.add(f["path"])
    return out


def all_references():
    refs = []
    for a, b in itertools.permutations(NODES, 2):
        for t in REF_TYPES:
            refs.append({"id": f"r{len(refs)}", "type": t, "edge": {"from": a, "to": b}})
            refs.append({"id": f"r{len(refs)}", "type": t, "edge": {"from": a, "to": b, "via": "x"}})
    return refs


class ExhaustiveQ1(unittest.TestCase):
    def test_every_stage_parameter_binding_judged_by_what_the_digitization_reads(self):
        """Domain: node sets (each node of NODES alone and every pair: 13 + 78) x roles (3) x documents (2) x pointer
        forms (5) x names (20): 54,600 bindings. Expected: the reference rule with the read sets measured on the
        digitization."""
        reads = read_by_digitization()
        self.assertTrue(reads["sensor"] and reads["scintillation"], reads)          # the sensing works at all
        node_sets = [[n] for n in NODES] + [list(p) for p in itertools.combinations(NODES, 2)]
        checked = mismatches = 0
        report = []
        for nodes in node_sets:
            params = []
            for role in ROLES:
                for doc in DOCUMENTS:
                    params.append({"name": f"p{len(params)}", "role": role, "nodes": nodes, "mechanism": "yield",
                                   "physical_bounds": [0.0, 1e9], "sampling_bounds": [0.0, 1e9],
                                   "bindings": [{"document": doc, "pointer": ptr.format(name)}
                                                for ptr in POINTERS for name in NAMES]})
            contract, plan = documents(params)
            got = flagged(chain.g4sim_findings(contract, plan), "binding.parameter_not_read", "$.parameters[")
            want = {f"$.parameters[{i}].bindings[{j}]" for i, par in enumerate(params) for j in q1_refused(par, reads)}
            checked += sum(len(p["bindings"]) for p in params)
            if got != want:
                mismatches += len(got ^ want)
                report.append((nodes, sorted(want - got)[:3], sorted(got - want)[:3]))
        self.assertEqual(checked, 91 * 3 * 2 * 5 * 20)
        self.assertEqual(mismatches, 0, report[:5])


class ExhaustiveQ2(unittest.TestCase):
    def test_every_injection_edge_judged_by_the_hand_off_rule(self):
        """Domain: every ordered pair of distinct nodes (156) x reference type (2) x edge form (2) x PDE split declared
        or not (2): 1,248 references."""
        refs = all_references()
        mismatches = []
        for split in (False, True):
            contract, plan = documents(references=refs, split=split, surfaces=["pc"] if split else None)
            got = flagged(chain.g4sim_findings(contract, plan), "binding.injection_before_stage3", "$.references[")
            want = {f"$.references[{i}]" for i, r in enumerate(refs) if q2_refused(r)}
            mismatches += [(split, p, refs[int(p[13:-1])]["edge"]) for p in sorted(got ^ want)]
        self.assertEqual(len(refs), 156 * 2 * 2)
        self.assertEqual(mismatches, [], mismatches[:5])


class ExhaustiveQ3(unittest.TestCase):
    def test_every_optical_injection_judged_by_the_efficiency_one_rule(self):
        """Domain: every ordered pair of distinct nodes (156) x reference type (2) x edge form (2) x PDE split in the
        plan (2) x declared sensor surfaces (absent or 3 lists) x stated efficiencies (13): 64,896 references."""
        refs = all_references()
        mismatches, n = [], 0
        for split in (False, True):
            for surfaces in (None,) + SURFACES:
                for eff in EFFICIENCIES:
                    contract, plan = documents(references=refs, split=split, surfaces=surfaces, efficiency=eff)
                    got = flagged(chain.g4sim_findings(contract, plan), "binding.injection_optical_pde", "$.references[")
                    want = {f"$.references[{i}]" for i, r in enumerate(refs) if q3_refused(r, split, surfaces or [], eff)}
                    n += len(refs)
                    mismatches += [(split, surfaces, eff, refs[int(p[13:-1])]["edge"]) for p in sorted(got ^ want)]
        self.assertEqual(n, 156 * 2 * 2 * 2 * 4 * 13)
        self.assertEqual(mismatches, [], mismatches[:5])


class ExhaustiveIntoSensor(unittest.TestCase):
    def test_every_injection_into_row_4b_is_refused(self):
        """A58. Domain: every ordered pair of distinct nodes (156) x reference type (2) x edge form (2) x PDE split
        in the plan (2) x declared sensor surfaces (absent or 3 lists) x stated efficiency (absent, or exactly 1 on
        the surface): 9,984 references."""
        refs = all_references()
        mismatches, n = [], 0
        for split in (False, True):
            for surfaces in (None,) + SURFACES:
                for eff in (None, {"pc": ["1"], "win": ["1"]}):
                    contract, plan = documents(references=refs, split=split, surfaces=surfaces, efficiency=eff)
                    got = flagged(chain.g4sim_findings(contract, plan), "binding.injection_single_pe",
                                  "$.references[")
                    want = {f"$.references[{i}]" for i, r in enumerate(refs) if into_sensor_refused(r)}
                    n += len(refs)
                    mismatches += [(split, surfaces, eff, refs[int(p[13:-1])]["edge"]) for p in sorted(got ^ want)]
        self.assertEqual(n, 156 * 2 * 2 * 2 * 4 * 2)
        self.assertEqual(sum(into_sensor_refused(r) for r in refs), 24)     # 12 sources into each of the 2 row-4b nodes
        self.assertEqual(mismatches, [], mismatches[:5])


if __name__ == "__main__":
    unittest.main()

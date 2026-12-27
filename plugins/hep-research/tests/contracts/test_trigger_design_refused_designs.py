"""Correct trigger designs that trigger-design/1-rc refuses: one for each row of group 1 of docs/dev/trigger-selection/schema-gaps.md.

Each case edits the passing SYNTHETIC design of trigger_design_fixtures.py into the smallest correct design with the property of its
row and names every error it gets. A row of table 1b also has a detour: another form that says nothing false and passes. A rule that is
changed to accept such a design makes its case fail here; the case then moves to the designs that pass."""
from __future__ import annotations

import copy
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests" / "contracts")]
from contracts.validate import validate_artifact  # noqa: E402
from trigger_design_fixtures import accidentals, independence, threshold, trigger_design  # noqa: E402

GAPS = ROOT / "docs" / "dev" / "trigger-selection" / "schema-gaps.md"


def named(rows: list, name: str) -> dict:
    return next(r for r in rows if r["id"] == name)


def refusals(edit) -> set:
    """Errors and open findings of the passing design after an edit: a design with either is not accepted."""
    document = trigger_design(lambda _d, ext: edit(ext))
    return {f.code.removeprefix("trigger_design.") for f in validate_artifact(document).findings if f.severity in ("error", "unresolved")}


# -- a stage without paths that has a budget: a buffer between the hardware and the software stage, which passes on every event
def buffer_stage(ext: dict, budget, **stage) -> None:
    stages = ext["graph"]["stages"]
    stages.insert(2, {"id": "disk_buffer", "kind": "buffer", "after": ["hardware"], "budget": budget, "dead_time": {"model": "none"}, **stage})
    stages[3]["after"] = ["disk_buffer"]


def budgeted_buffer(table: bool | None):
    """table: with the no-path pattern, without a table, or (None) without any rate entry."""
    def edit(ext: dict) -> None:
        buffer_stage(ext, {"headroom": 0.2, "buffer_s": 1000.0, "buffer_bytes": 1.0e10})
        for block in [ext["rate_estimate"], *ext["robustness"]] if table is not None else []:
            for column in block["columns"]:
                fed = column["stages"][0]
                entry = {k: fed[k] for k in ("or_rate_hz", "or_rate_uncertainty_hz", "bandwidth_Bps", "bandwidth_uncertainty_Bps")}
                entry |= {"stage": "disk_buffer", "usage": {"buffer_s": 100.0, "buffer_bytes": 1.0e8}}
                if table:
                    entry["pattern_table"] = {"prescale_state": "after-prescale", "patterns": [
                        {"paths": [], "rate_hz": fed["or_rate_hz"], "bandwidth_Bps": fed["bandwidth_Bps"]}]}
                column["stages"].insert(1, entry)
    return edit


# -- a limit on the average: 100 Hz and 200 Hz for equal times, 150 Hz on average, 220 Hz and 110 Hz in the variation (165 Hz)
def averaged_limit(ext: dict) -> None:
    ext["graph"]["stages"][2]["budget"].update(headroom=0.0, rate_hz=170.0)


# -- the software reference starts on whatever the hardware stage accepts; the analysis asks for its random trigger
def open_seeds(ext: dict) -> None:
    named(ext["paths"], "sw_jet")["seeds"] = []


# -- a looser coincidence of the same planes, without the veto, as the reference of the full one
def looser_reference(detour: bool):
    """The path asks for 4 of 4 planes above 4 and few veto hits, the reference for 3 of 4 planes above 0.5. The detour counts planes:
    planes above 4 are also above 0.5, so the path may state both counts."""
    planes = [f"plane_{i}_amplitude" for i in range(1, 5)]

    def coincidence(k: int, value: float) -> dict:
        return {"op": "k-of-n", "k": k, "n": 4, "window_s": 1e-7, "accidentals": accidentals(), "channel_independence": independence(),
                "terms": [threshold(p, value, "minimum-ionizing signal") for p in planes]}

    def edit(ext: dict) -> None:
        path, reference = named(ext["paths"], "hw_coincidence"), named(ext["paths"], "hw_random")
        veto = {**threshold("veto_hits", 4.0, "count"), "comparison": "<="}
        path["class"] = reference["class"] = "event"
        if detour:
            reference["logic"] = threshold("planes_above_low", 3.0, "count")
            path["logic"] = {"op": "and", "terms": [threshold("planes_above_low", 4.0, "count"), threshold("planes_above_high", 4.0, "count"), veto]}
            cuts = ["planes_above_low", "planes_above_high", "veto_hits"]
            named(ext["efficiency_plan"], "coincidence_unbiased").update(method="bootstrap", chain={"variable": "planes_above_low", "nested": True})
        else:
            reference["logic"] = coincidence(3, 0.5)
            path["logic"] = {"op": "and", "terms": [coincidence(4, 4.0), veto]}
            cuts = [*planes, "veto_hits"]
        path["probed_variables"] = list(cuts)
        named(ext["offline_binding"], "time_difference")["trigger_variables"] = list(cuts)
    return edit


# -- a software path that accepts every event of its seed and writes it to a stream of its own
def path_without_cut(detour: bool):
    def edit(ext: dict) -> None:
        ext["graph"]["streams"].append({"id": "scouting", "event_content": "trigger objects", "event_size_bytes": 0.0})
        ext["paths"].append({"id": "sw_scouting", "stage": "software", "class": "event", "role": "physics", "seeds": ["hw_random"],
                             "streams": ["scouting"], "logic": {"op": "external", "cut_variables": []}, "probed_variables": []})
        for block in [ext["rate_estimate"], *ext["robustness"]]:
            for column in block["columns"]:
                for pattern in column["stages"][1].get("pattern_table", {}).get("patterns", []):
                    if pattern["paths"] == ["sw_jet"]:
                        pattern["paths"] = ["sw_jet", "sw_scouting"]
        if detour:
            ext["paths"][-1].update(seeds=["hw_muon"], probed_variables=["online_muon_pt"])
            plan = copy.deepcopy(named(ext["efficiency_plan"], "muon_orthogonal"))
            ext["efficiency_plan"].append({**plan, "id": "scouting_orthogonal", "path": "sw_scouting"})
            named(ext["offline_binding"], "muon_pt")["paths"].append("sw_scouting")
    return edit


def lossless_stream(detour: bool):
    sample = {"unreduced_sample": {"kind": "unreduced", "fraction": 1.0, "sizing_plan": "coincidence_injection"}} if detour else {}
    return lambda ext: buffer_stage(ext, "not-applicable", streaming=True, **sample)


def no_search(detour: bool):
    def edit(ext: dict) -> None:
        search = ext.pop("optimization")
        if detour:
            ext["optimization"] = {"method": "user-candidates", "evaluations": 1, **{k: search[k] for k in ("optimization_samples", "evaluation_samples")}}
        else:
            ext["samples"].pop()                              # the sample that judged the search
    return edit


# -- a processing time for each of two threads of a core: 2,000 Hz need 60 cores by the product, and 30 in truth
def time_per_thread(detour: bool):
    def edit(ext: dict) -> None:
        ext["graph"]["stages"][2]["budget"].update(cpu_s_per_event=0.06, farm_cores=100.0 if detour else 50.0)
        for block in [ext["rate_estimate"], *ext["robustness"]]:
            for column in block["columns"]:
                column["stages"][1]["usage"]["cpu_s_per_event"] = 0.03
    return edit


# row name in schema-gaps.md -> [(design, every error or open finding it gets)]
NO_FORM = {
    "budgeted-stage-without-paths": [(budgeted_buffer(None), {"td4_column_missing"}), (budgeted_buffer(False), {"td3_pattern_table_missing"}),
                                     (budgeted_buffer(True), {"td3_or_rate_mismatch", "td3_bandwidth_mismatch"})],
    "limit-on-the-average": [(averaged_limit, {"td4_budget_exceeded"})],
    "seeds-read-as-requirements": [(open_seeds, {"td1_reference_not_independent"})],
}
# row name -> (design, what it gets, the detour that passes)
DETOUR = {
    "looser-reference": (looser_reference(False), {"td1_reference_not_independent"}, looser_reference(True)),
    "path-without-cut": (path_without_cut(False), {"td1_plan_missing", "td1_probed_variables_missing"}, path_without_cut(True)),
    "lossless-streaming-stage": (lossless_stream(False), {"td8_unreduced_sample_missing"}, lossless_stream(True)),
    "time-per-thread": (time_per_thread(False), {"td4_budget_exceeded"}, time_per_thread(True)),
    "no-search": (no_search(False), {"td6_optimization_missing"}, no_search(True)),
}


class RefusedDesigns(unittest.TestCase):
    def test_no_form_passes(self):
        self.assertEqual(refusals(lambda _ext: None), set())
        for name, designs in NO_FORM.items():
            for number, (design, expected) in enumerate(designs):
                with self.subTest(row=name, form=number):
                    self.assertEqual(refusals(design), expected)

    def test_only_a_detour_passes(self):
        for name, (design, expected, detour) in DETOUR.items():
            with self.subTest(row=name):
                self.assertEqual(refusals(design), expected)
                self.assertEqual(refusals(detour), set())

    def test_the_page_lists_these_rows(self):
        text = GAPS.read_text(encoding="utf-8")
        for title, cases in (("### 1a.", NO_FORM), ("### 1b.", DETOUR)):
            section = re.split(r"\n#{2,3} ", text[text.index(title) + 4:])[0]
            self.assertEqual(sorted(re.findall(r"^\| `([a-z-]+)`", section, re.M)), sorted(cases))


if __name__ == "__main__":
    unittest.main()

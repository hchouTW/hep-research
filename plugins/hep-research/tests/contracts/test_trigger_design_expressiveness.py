"""Gate X1: eight published trigger architectures, encoded with structure only in trigger_design_expressiveness/, fit trigger-design/1-rc.
Which construct a file uses is read from the file. Whether each number is in its source is checked by a reviewer, not here."""
from __future__ import annotations

import copy
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT)]
from contracts import CONTRACTS_VERSION  # noqa: E402
from contracts.validate import validate_artifact  # noqa: E402

FOLDER = Path(__file__).resolve().parent / "trigger_design_expressiveness"
ARXIV = re.compile(r"arxiv:\d{4}\.\d{4,5}")
# file -> (the constructs it must use, the sources it may cite)
ENCODINGS = {
    "collider_two_level": ({"G1", "G2", "G6", "G7", "G9"}, {"2007.12539", "1611.09661", "2309.05466", "2403.16134", "2006.10165"}),
    "software_trigger_with_buffer": ({"G1", "G2", "G4", "G9"}, {"2506.20309", "2305.10515", "2503.19582", "2502.09557"}),
    "low_multiplicity_ee": ({"G5", "G7"}, {"2407.00965"}),
    "space_spectrometer": ({"G3", "G5", "G6"}, {"1402.0467", "1402.0437", "2006.13210", "2007.08392"}),
    "neutrino_telescope": ({"G2", "G3", "G9"}, {"1109.6096", "0810.4930"}),
    "lartpc_burst": ({"G1", "G2", "G3"}, {"2002.03010"}),
    "self_triggered_xenon": ({"G3", "G5"}, {"1906.00819", "2212.11032"}),
    "anomaly_score_path": ({"G3", "G4", "G8"}, {"2312.10009", "2006.10165"}),
}
LIMITS = {"rate_hz", "bandwidth_Bps", "cpu_s_per_event", "farm_cores", "latency_s", "buffer_s", "buffer_bytes", "storage_or_downlink_Bps"}


def load(name: str) -> dict:
    return json.loads((FOLDER / f"{name}.json").read_text(encoding="utf-8"))


def stated(block, key) -> bool:
    return isinstance(block, dict) and block.get(key) not in (None, "unknown", "not-applicable", [], {})


def prescale_changes(ext: dict) -> bool:
    """A path has two prescales in two columns, or is off in one and not in the other. A path that a column leaves out keeps its own prescale."""
    for path in ext["paths"]:
        values = {column.get("prescales", {}).get(path["id"], path.get("prescale", 1)) for column in ext["prescale_columns"]}
        if len(values - {"unknown"}) >= 2 or values == {0, "unknown"}:
            return True
    return False


def combines_objects(bindings: list, plans: list) -> bool:
    """A binding of several objects states how they are combined, and it, or a plan of one of its paths, states the independence assumption
    with its test. Only the presence of the statement is read: it may also say that independence is not assumed."""
    def tested(block) -> bool:
        return stated(block.get("combination"), "independence_assumption") and "independence_test" in block["combination"]

    return any(isinstance(b.get("object_multiplicity"), int) and b["object_multiplicity"] >= 2 and stated(b.get("combination"), "built_from")
               and (tested(b) or any(tested(p) for p in plans if p.get("path") in b["paths"])) for b in bindings)


def constructs(ext: dict) -> set:
    """The constructs G1 to G9 of the task that a design uses (docs/dev/trigger-selection/tasks/T3.md)."""
    stages, streams = ext["graph"]["stages"], ext["graph"].get("streams", [])
    kinds = {s["id"]: s["kind"] for s in stages}
    plans, bindings = ext.get("efficiency_plan", []), ext.get("offline_binding", [])
    bindings = bindings if isinstance(bindings, list) else []     # "not-applicable"
    found = {
        "G1": any(isinstance(s.get("budget"), dict) and len(LIMITS & set(s["budget"])) >= 2 and any(stated(s["budget"], k) for k in LIMITS) for s in stages),
        "G2": len(stages) >= 2 and any(kinds[before] != s["kind"] for s in stages for before in s.get("after", [])),
        "G3": any(p["class"] not in ("event", "unknown") for p in ext["paths"]),
        "G4": (ext.get("objective") or {}).get("family") in ("multi-signal", "signal-family-coverage-per-bandwidth"),
        "G5": any(stated(p, "method") and (stated(p, "reference_path") or stated(p, "injection")) for p in plans),
        "G6": prescale_changes(ext),
        "G7": combines_objects(bindings, plans),
        "G8": ext["mode"] == "incremental" and bool((ext.get("existing_menu") or {}).get("paths"))
              and bool({p["id"] for p in ext["paths"]} - set(ext["existing_menu"]["paths"])),
        "G9": len({s["event_content"] for s in streams if stated(s, "event_content") and "event_size_bytes" in s}) >= 2,
    }
    return {name for name, used in found.items() if used}


def cited(value) -> set:
    """Every evidence id in a document."""
    if isinstance(value, list):
        return set().union(*map(cited, value), set())
    if isinstance(value, dict):
        return set(value.get("evidence_ids", [])) | cited([v for k, v in value.items() if k != "evidence_ids"])
    return set()


def problems(document: dict, sources: set) -> list:
    """What makes a file no valid encoding: errors of the validator, another status, an id that is not one of the named sources."""
    found = [f.code for f in validate_artifact(document).findings if f.severity == "error"]
    if document["status"] != ["illustrative"]:
        found.append("status")
    if document["bindings"] != {"experiments": [], "theory": []}:
        found.append("bindings")
    ids = cited(document["extension"])
    if not ids or not all(ARXIV.fullmatch(i) and i.removeprefix("arxiv:") in sources for i in ids):
        found.append("source")
    return found


class Expressiveness(unittest.TestCase):
    def test_every_architecture_validates(self):
        self.assertEqual({p.stem for p in FOLDER.glob("*")}, set(ENCODINGS))
        for name, (_, sources) in ENCODINGS.items():
            with self.subTest(name=name):
                document = load(name)
                self.assertEqual(problems(document, sources), [])
                self.assertEqual({document["contract_version"], document["versions"]["contracts"]}, {CONTRACTS_VERSION})

    def test_every_construct_is_used(self):
        used = {name: constructs(load(name)["extension"]) for name in ENCODINGS}
        for name, (needed, _) in ENCODINGS.items():
            with self.subTest(name=name):
                self.assertLessEqual(needed, used[name])
        self.assertEqual(set().union(*used.values()), {f"G{i}" for i in range(1, 10)})

    def test_defects_are_seen(self):
        def drop_ids(value):
            for item in value.values() if isinstance(value, dict) else value if isinstance(value, list) else ():
                drop_ids(item)
            if isinstance(value, dict):
                value.pop("evidence_ids", None)

        for name, (_, sources) in ENCODINGS.items():
            with self.subTest(name=name):
                without, foreign, other = (copy.deepcopy(load(name)) for _ in range(3))
                drop_ids(without["extension"])
                self.assertIn("trigger_design.td9_evidence_missing", problems(without, sources))
                foreign["extension"]["graph"]["evidence_ids"] = ["arxiv:0000.00000"]
                self.assertEqual(problems(foreign, sources), ["source"])
                other["status"] = ["synthetic", "unvalidated"]
                self.assertIn("status", problems(other, sources))

    def test_a_dropped_construct_is_seen(self):
        """Each edit removes one construct from a file that must use it."""
        edits = {
            "G1": ("collider_two_level", lambda e: [s.update(budget="not-applicable") for s in e["graph"]["stages"]]),
            "G2": ("neutrino_telescope", lambda e: [s.pop("after", None) for s in e["graph"]["stages"]]),
            "G3": ("lartpc_burst", lambda e: [p.update({"class": "event"}) for p in e["paths"]]),
            "G4": ("anomaly_score_path", lambda e: e["objective"].update(family="single-signal")),
            "G5": ("self_triggered_xenon", lambda e: [p.update(method="unknown") for p in e["efficiency_plan"]]),
            "G6": ("space_spectrometer", lambda e: e["prescale_columns"].__delitem__(slice(1, None))),
            "G7": ("low_multiplicity_ee", lambda e: [b.pop("combination", None) for b in e["offline_binding"]]),
            "G8": ("anomaly_score_path", lambda e: e.update(mode="new")),
            "G9": ("software_trigger_with_buffer", lambda e: [s.update(event_content="all") for s in e["graph"]["streams"]]),
        }
        self.assertEqual(len(edits), 9)
        for construct, (name, edit) in edits.items():
            with self.subTest(construct=construct):
                ext = load(name)["extension"]
                before = constructs(ext)
                edit(ext)
                self.assertEqual(before - constructs(ext), {construct})

    def test_a_construct_needs_its_content(self):
        """Columns with the same prescales are no G6; an independence statement of another path is no G7."""
        ext = load("collider_two_level")["extension"]
        for column in ext["prescale_columns"]:
            column["prescales"] = dict(ext["prescale_columns"][0]["prescales"])
        self.assertNotIn("G6", constructs(ext))
        ext = load("low_multiplicity_ee")["extension"]
        for binding in ext["offline_binding"]:
            binding["paths"] = ["cdc_track_reference"]
        self.assertNotIn("G7", constructs(ext))


if __name__ == "__main__":
    unittest.main()

"""The synthetic numbers of trigger-and-selection-design.md (hep-measurement) are recomputed with the commands that the
page gives, and the artifact fields that it names exist in the trigger-design schema."""
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PAGE = (ROOT / "skills/hep-measurement/references/trigger-and-selection-design.md").read_text(encoding="utf-8")
FLAT = " ".join(PAGE.split())
PASSAGE = FLAT.split("**A cut on a trained score**", 1)[-1].split("- **Artifact**", 1)[0]
SCRIPTS = ROOT / "skills/hep-detector/scripts"


def run(script, *args):
    p = subprocess.run([sys.executable, "-I", str(SCRIPTS / script), *args], capture_output=True, text=True, timeout=120)
    return p.returncode, json.loads(p.stdout)


def live_fractions(*rates):
    args = ["dead-time"]
    for item in ("dead_time_model=non-paralyzable", "dead_time_s=2e-5", f"input_rates_hz={json.dumps(rates)}"):
        args += ["--set", item]
    return [b["live_fraction"] for b in run("coincidence_logic.py", *args)[1]["bins"]]


class LiveFraction(unittest.TestCase):
    def test_table(self):
        for name, eff, quiet, busy in (("Loose", 0.95, 2000, 20000), ("Tight", 0.90, 1000, 10000)):
            with self.subTest(trigger=name):
                f = live_fractions(quiet, busy)
                mean = live_fractions((quiet + busy) // 2)[0]
                row = next(line for line in PAGE.splitlines() if line.startswith(f"| {name} |")).replace("*", "")
                self.assertEqual(row, f"| {name} | {f[0]:.3f}, {f[1]:.3f} | {eff * (0.75 * f[0] + 0.25 * f[1]):.3f} | "
                                      f"{eff * mean:.3f} |")


class Sizing(unittest.TestCase):
    def test_prescales(self):
        text = re.search(r'SIZING\.json is `(\{.*?\})`;', FLAT).group(1)
        found = []
        for efficiency in (0.98, 0.90):
            doc = json.loads(text)
            doc["bins"][0]["efficiency"] = efficiency
            with tempfile.TemporaryDirectory() as td:
                path = Path(td) / "sizing.json"
                path.write_text(json.dumps(doc), encoding="utf-8")
                code, out = run("reference_sizing.py", "--input", str(path))
            self.assertEqual(code, 0)
            found.append((out["largest_prescale"], round(out["bins"][0]["required_reference_events"])))
        self.assertEqual(found, [(127, 784), (27, 3600)])
        self.assertIn("127 at an efficiency of 0.98 but 27 at 0.90", FLAT)
        self.assertIn("4.6 times as many reference events (3600 against 784)", FLAT)


class ScoreCut(unittest.TestCase):
    """The example of a score cut under a rate budget, with the optimizer: the cut follows from the OR with the other path."""

    @staticmethod
    def chosen_cut(with_other_path, budget_hz=300.5, draft=False, change=None):
        n = 1000  # one second of unbiased events; every tenth one fires the other path, whatever its score

        def events(k):  # the four samples hold different events
            return {"score": [(i * 617 % n + 0.1 * (k + 1)) / n for i in range(n)], "other": [int(i % 10 == k) for i in range(n)]}
        above = lambda name, value: {"op": "threshold", "variable": name, "comparison": ">", "value": value}  # noqa: E731
        problem = {
            "problem_id": "score-cut", "condition_bins": [{"id": "all", "prescale_column": "all", "wall_clock_s": 1}],
            "prescale_columns": [{"id": "all", "prescales": {"score": 1, "other": 1}, "budget": {"headroom": 0, "rate_hz": budget_hz}}],
            "prescale_model": "independent-random", "dead_time": {"model": "none"},
            "streams": {"physics": {"bytes": 1000}},
            "paths": [{"id": "score", "logic": above("score", {"gene": "cut"}), "streams": ["physics"]},
                      {"id": "other", "logic": above("other", 0.5), "streams": ["physics"], "role": "monitoring"}],
            "menu": ["score"], "fixed_paths": ["other"] if with_other_path else [],
            "offline": [{"id": "score_again", "logic": above("score", {"gene": "cut"})}],
            "search_space": [{"name": "cut", "type": "levels", "levels": [0.6, 0.7, 0.8, 0.9]}],
            "processes": [{"id": "signal", "kind": "signal", "rate_per_live_second": {"all": 1}}],
            "objective": {"figure_of_merit": "yield"}, "selection_rule": {"rule": "best-figure-of-merit"},
            "search": {"method": "grid"},
            "samples": [{"id": f"{kind}_{role}", "role": role, "kind": kind, "condition_bin": "all", "origin": "synthetic", "status": ["synthetic"],
                         "weight_column": None, "events": events(k),
                         **({"source_class": "zero-bias", "live_time_s": 1} if kind == "rate" else {"process": "signal"})}
                        for k, (kind, role) in enumerate((a, b) for a in ("rate", "signal") for b in ("optimization", "evaluation"))]}
        if change:
            change(problem, events)
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "problem.json"
            path.write_text(json.dumps(problem), encoding="utf-8")
            code, out = run("trigger_selection_optimize.py", "--input", str(path), *(["--out", str(Path(td) / "out")] if draft else []))
            if draft:
                return json.loads((Path(td) / "out" / "trigger_design.json").read_text(encoding="utf-8"))
        if change:
            return code, out
        chosen = out["chosen"]
        return code, chosen["design"]["cut"], round(chosen["evaluation"]["columns"][0]["rate_hz"])

    def test_cut_follows_from_the_menu(self):
        # the path alone fills the budget at 0.70; the menu has 370 Hz there, so the cut moves to 0.80
        self.assertEqual(self.chosen_cut(False), (0, 0.7, 300))
        self.assertEqual(self.chosen_cut(True, budget_hz=370.5), (0, 0.7, 370))
        self.assertEqual(self.chosen_cut(True), (0, 0.8, 280))
        self.assertIn("alone reaches 300 Hz with a cut at 0.70, but the menu then has 370 Hz. A cut at 0.80 gives 200 Hz for the path "
                      "and 280 Hz for the menu", FLAT)

    # The next tests pin some words of the page on purpose: they carry the direction of a statement that the test shows.

    def test_no_limit_for_a_single_path(self):
        def limit_one_path(problem, _):
            problem["paths"][0]["budget"] = {"headroom": 0, "rate_hz": 100}
        code, out = self.chosen_cut(True, change=limit_one_path)
        self.assertEqual((code, out["status"]), (2, "rejected"))
        self.assertIn("unknown keys ['budget']", out["error"])
        self.assertIn("The optimizer has no limit for a single path", PASSAGE)

    def test_a_limit_on_the_mean_entered_for_each_column_is_stricter(self):
        """500 Hz of events in the quiet column, 1 kHz in the busy one, equal times, and a limit of 250 Hz on the mean."""
        def two_columns(problem, events):
            bins = {"quiet": 2, "busy": 1}  # live time of 1000 events
            problem["condition_bins"] = [{"id": b, "prescale_column": b, "wall_clock_s": 1} for b in bins]
            column = problem["prescale_columns"][0]
            problem["prescale_columns"] = [dict(column, id=b) for b in bins]
            problem["processes"][0]["rate_per_live_second"] = dict.fromkeys(bins, 1)
            samples = [dict(s, id=f"{s['id']}_{b}", condition_bin=b, **({"live_time_s": t} if s["kind"] == "rate" else {}))
                       for b, t in bins.items() for s in problem["samples"]]
            problem["samples"] = [dict(s, events=events(k)) for k, s in enumerate(samples)]

        def cut_and_rates(limit):
            code, out = self.chosen_cut(False, budget_hz=limit, change=two_columns)
            return code, out["chosen"]["design"]["cut"], [round(c["rate_hz"]) for c in out["chosen"]["evaluation"]["columns"]]
        code, cut, rates = cut_and_rates(300.5)
        self.assertEqual((code, cut, rates), (0, 0.7, [150, 300]))
        self.assertLess(sum(rates) / 2, 250)  # this cut keeps the limit on the mean, but not the limit for each column:
        self.assertEqual(cut_and_rates(250.5), (0, 0.8, [100, 200]))
        self.assertIn("The optimizer has no limit on the mean over several columns: entered for each column it is stricter than needed", FLAT)

    def test_optimizer_writes_a_threshold(self):
        path = next(p for p in self.chosen_cut(True, draft=True)["extension"]["paths"] if p["id"] == "score")
        self.assertEqual((path["class"], path["logic"]["op"], path["logic"]["variable"]), ("event", "threshold", "score"))
        self.assertIn("The optimizer writes the path with the `class` `event` and the `op` `threshold`. Set both to `score`", PASSAGE)

    def test_what_the_contract_compares(self):
        """A path of a complete design turned into a cut on a score at 0.8, with the working point 0.5 and an input that the reference
        sw_jet cuts on."""
        sys.path.insert(0, str(ROOT))
        from contracts.validate import validate_artifact

        def codes(op, probed):
            doc = json.loads((ROOT / "contracts/fixtures/artifacts/valid/trigger_design_complete.json").read_text(encoding="utf-8"))
            path = next(p for p in doc["extension"]["paths"] if p["id"] == "sw_muon")
            path.update({"class": "score" if op == "score" else "event", "probed_variables": ["online_muon_pt", "net", *probed],
                         "logic": {"op": op, "variable": "net", "comparison": ">=", "value": 0.8, "cut_variables": ["online_jet_et"]},
                         "score": {"model": "network 2", "working_point": 0.5, "rate_stability_check": "rate against intensity"}})
            return {f.code.split(".")[-1]: f.severity for f in validate_artifact(doc).findings}
        differs, dependent = "td0_working_point_differs", "td1_reference_not_independent"
        compared = [op for op in ("threshold", "score") if codes(op, []).get(differs) == "warning"]
        self.assertEqual(compared, ["score"])
        self.assertIn(f"compares the cut with `working_point` only for the `op` `{compared[0]}`", PASSAGE)
        self.assertNotIn(dependent, codes("score", []))
        self.assertEqual(codes("score", ["online_jet_et"]).get(dependent), "error")
        self.assertIn("in `cut_variables` of this node and also in `probed_variables` of the path", PASSAGE)
        self.assertIn("refuses it only if `probed_variables` names the input", PASSAGE)

    def test_a_looser_cut_on_the_same_score(self):
        """The bootstrap plan of a complete design, with path and reference turned into cuts on one score at 0.8 and 0.5."""
        sys.path.insert(0, str(ROOT))
        from contracts.validate import validate_artifact

        def verdict(op):
            doc = json.loads((ROOT / "contracts/fixtures/artifacts/valid/trigger_design_complete.json").read_text(encoding="utf-8"))
            plan = next(p for p in doc["extension"]["efficiency_plan"] if p["id"] == "tight_bootstrap")
            self.assertEqual((plan["method"], plan["path"], plan["reference_path"]), ("bootstrap", "sw_muon_tight", "sw_muon_loose"))
            plan["chain"]["variable"] = "net"
            for path in doc["extension"]["paths"]:
                if path["id"] in ("sw_muon_tight", "sw_muon_loose"):
                    value = 0.8 if path["id"] == "sw_muon_tight" else 0.5
                    path.update({"class": "score" if op == "score" else "event",
                                 "logic": {"op": op, "variable": "net", "comparison": ">=", "value": value},
                                 "score": {"model": "network 2", "working_point": value, "rate_stability_check": "rate against intensity"}})
                    if path["role"] == "physics":
                        path["probed_variables"] = ["net"]
            return {f.code.split(".")[-1] for f in validate_artifact(doc).findings if f.severity in ("error", "unresolved")}
        self.assertEqual(verdict("score") - verdict("threshold"), {"td1_chain_not_decided", "td1_implication_not_decided"})
        self.assertFalse({x for x in verdict("threshold") if x.startswith("td1_")})
        self.assertIn("a `bootstrap` plan whose reference is a looser cut on the same score stays `unresolved`. For such a pair keep `event` "
                      "and `threshold` in both paths", PASSAGE)

    def test_passage_names_fields_of_the_schema(self):
        text = (ROOT / "contracts/schemas/ext_trigger_design.json").read_text(encoding="utf-8")
        for name in ("model", "working_point", "rate_stability_check", "cut_variables", "probed_variables", "score"):
            with self.subTest(name=name):
                self.assertIn(f"`{name}`" if name != "score" else "`paths[].score`", PASSAGE)
                self.assertIn(f'"{name}": {{', text)


class ArtifactFields(unittest.TestCase):
    def test_named_fields_are_in_the_schema(self):
        schema = json.loads((ROOT / "contracts/schemas/ext_trigger_design.json").read_text(encoding="utf-8"))
        known = set()

        def walk(node):
            if isinstance(node, dict):
                known.update(node.get("properties", {}))
                for value in node.values():
                    walk(value)
            elif isinstance(node, list):
                for value in node:
                    walk(value)
        walk(schema)
        elsewhere = {"corrections", "trigger_plan_ref", "trigger_design_ref", "unresolved_inputs"}  # measurement-spec, envelope
        blocks = re.findall(r"- \*\*Artifact\*\*: (.*?)(?=\n- \*\*|\n\n)", PAGE, re.S)
        self.assertEqual(len(blocks), 9)
        for block in blocks:
            for name in re.findall(r"`([a-z_.\[\]]+)`", block):
                for part in name.replace("[]", "").split("."):
                    if part not in elsewhere | {"selection", "unresolved", "planned"}:
                        with self.subTest(name=name):
                            self.assertIn(part, known)


if __name__ == "__main__":
    unittest.main()

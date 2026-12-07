"""hep-statistics R4: the Step 0 table of SKILL.md is a decision tree (question type, then construction, then tool).

- The question types are bold labels in the Request column, in the order of the plan (estimate or interval, test or
  significance, consistency or GoF, model comparison, combination, inverse problem, prediction or design, selection
  and cutflow), with one final row for every type (writing the result).
- Every row is a routing exit with routing cases in tests/routing/cases.json (ROW_CASES); every question type has at
  least three cases that must reach hep-statistics; at least 15 boundary cases tie hep-statistics to the six
  neighbouring skills, including the cutflow, efficiency and simcal boundaries.
- Every tool the table names prints --help.
- The frozen list of Step 0 default tools in docs/dev/hep-statistics-plan/R4.md (development record; source repository
  only) stays routed by the Default column. Skipped where the record is not present (the upload package).
"""
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PLUGIN))
from tests.skills.hep_statistics.test_core_stats_guide import ROUTES, SKILL, table_tools  # noqa: E402

CASES = PLUGIN / "tests" / "routing" / "cases.json"
RECORD = PLUGIN / "docs" / "dev" / "hep-statistics-plan" / "R4.md"
QUESTION_TYPES = ("Estimate, interval", "Test, significance", "Consistency, GoF", "Model comparison", "Combination",
                  "Inverse problem", "Prediction, design", "Selection, cutflow", "Any type")
TOOL = re.compile(r"(cs|sc)/([a-z0-9_]+\.py)(?: ([a-z][a-z0-9-]*)(?![.\w]))?")

# Request-column prefix of each row (without the bold type label) -> routing cases that exercise it
ROW_CASES = {
    "count, known b": ["st-direct-1", "t19-quick-1", "an-neighbor-1"],
    "Count, uncertain b": ["st-t46-nat-2", "r4-cls-unc-1"],
    "Bins with nuisances": ["r4-shape-1", "r4-shape-2", "st-impacts-1"],
    "Unbinned fit": ["r4-unbinned-1", "st-roofit-2", "dr-route-cb-nb-2", "st-sweights-1"],
    "Fit to published points": ["th-neighbor-1", "st-t46-break-1", "v1-r3-positron-1", "v1-r3-positron-2"],
    "PDF set and new data": ["r4-pdf-1", "s12-reweight-1", "s12-profile-1"],
    "Flux ratio across a charge-sign reversal": ["v1-r4-transition-1", "v1-r4-transition-2"],
    "Ratio with covariance": ["st-t46-ratio-1", "st-t46-nat-6"],
    "MCMC posterior": ["st-bayes-1", "st-t46-nat-3"],
    "Simulator parameters": ["st-simcal-1", "st-simcal-nat-1", "r4-simcal-nb-1"],
    "discovery": ["r4-disc-1", "r4-disc-2"],
    "Scan look-elsewhere": ["st-lee-1", "st-t46-bump-1", "st-t46-nat-4"],
    "counts vs fitted templates": ["st-gof-1", "r4-gof-1", "r4-gof-2"],
    "Do split samples agree": ["b-ms-split-1", "b-ms-split-2"],
    "Model comparison": ["r4-modcmp-1", "r4-modcmp-2", "r4-modcmp-3"],
    "Combination": ["st-direct-2", "st-t46-comb-1", "r4-comb-1"],
    "D'Agostini iterations": ["d-st-unfold-1", "d-st-unfold-2", "st-t46-nat-5"],
    "reach at k times the exposure": ["c-st-proj-1", "c-st-proj-2", "st-sensitivity-1", "r4-asimov-1"],
    "Background tail from a control region": ["c-st-tail-1", "c-st-tail-2"],
    "efficiency, k of n pass": ["r4-eff-1", "st-teff-2", "r4-eff-nb-1"],
    "Cutflow design, yields, step efficiencies": ["r4-cutflow-1", "r4-cutflow-2", "r4-cutflow-3", "r4-cutflow-4"],
    "write the result": ["r4-result-1", "r4-result-2"],
}
NEIGHBOURS = ("hep-measurement", "hep-detector", "hep-theory", "hep-computing", "hep-ml", "hep-citations")


def table_rows() -> list[list[str]]:
    text = SKILL.read_text(encoding="utf-8")
    block = text[text.index("| Request | Default | Fallback |"):]
    rows = []
    for line in block.splitlines()[2:]:
        if not line.startswith("|"):
            break
        rows.append([c.strip() for c in line.strip().strip("|").split("|")])
    return rows


def split_label(request: str) -> tuple[str | None, str]:
    m = re.match(r"\*\*([^*]+)\*\*:?\s*(.*)", request)
    return (m.group(1), m.group(2) or m.group(1)) if m else (None, request)


def cases() -> dict:
    return {c["id"]: c for c in json.loads(CASES.read_text(encoding="utf-8"))["cases"]}


def row_types() -> list[tuple[str, str]]:
    """(question type, request text without the label) for every row; unlabelled rows belong to the type above."""
    out, current = [], None
    for request, _default, _fallback in table_rows():
        label, rest = split_label(request)
        current = label or current
        out.append((current, rest))
    return out


def default_tools() -> set:
    """(script, subcommand or None) named in the Default column."""
    out = set()
    for _request, default, _fallback in table_rows():
        last = None
        for tok in re.findall(r"`([^`]+)`", default):
            m = TOOL.match(tok)
            if m:
                last = ("core/stats/" if m.group(1) == "cs" else "skills/hep-statistics/scripts/") + m.group(2)
                out.add((last, m.group(3)))
            elif last and re.fullmatch(r"[a-z][a-z0-9-]+", tok):
                out.add((last, tok))
    return out


class DecisionOrder(unittest.TestCase):
    def test_question_types_in_order(self):
        labels = [split_label(r[0])[0] for r in table_rows() if split_label(r[0])[0]]
        self.assertEqual(labels, list(QUESTION_TYPES))

    def test_first_row_carries_a_label(self):
        self.assertIsNotNone(split_label(table_rows()[0][0])[0])

    def test_every_row_names_a_default(self):
        for request, default, fallback in table_rows():
            with self.subTest(row=request):
                self.assertTrue(default and fallback)


class RoutingExits(unittest.TestCase):
    def setUp(self):
        self.cases = cases()

    def test_every_row_has_routing_cases(self):
        for qtype, rest in row_types():
            with self.subTest(row=rest):
                keys = [k for k in ROW_CASES if rest.startswith(k)]
                self.assertEqual(len(keys), 1, f"row {rest!r} needs exactly one ROW_CASES entry")
                for cid in ROW_CASES[keys[0]]:
                    self.assertIn(cid, self.cases)

    def test_no_stale_row_cases(self):
        rests = [rest for _qtype, rest in row_types()]
        for key in ROW_CASES:
            with self.subTest(key=key):
                self.assertTrue(any(r.startswith(key) for r in rests), key)

    def test_three_trigger_cases_per_question_type(self):
        per_type: dict[str, set] = {}
        for qtype, rest in row_types():
            key = next(k for k in ROW_CASES if rest.startswith(k))
            hits = {c for c in ROW_CASES[key] if self.cases[c]["expected_primary"] == "hep-statistics"}
            per_type.setdefault(qtype, set()).update(hits)
        for qtype in QUESTION_TYPES[:-1]:
            with self.subTest(question_type=qtype):
                self.assertGreaterEqual(len(per_type.get(qtype, ())), 3, per_type.get(qtype))

    def test_boundary_cases(self):
        seen = {}
        for c in self.cases.values():
            if c["kind"] not in ("neighboring", "negative"):
                continue
            pair = {c["expected_primary"], c.get("not")}
            if "hep-statistics" in pair:
                other = (pair - {"hep-statistics"}).pop() if len(pair) == 2 else None
                if other in NEIGHBOURS:
                    seen.setdefault(other, []).append(c["id"])
        self.assertGreaterEqual(sum(len(v) for v in seen.values()), 15, seen)
        self.assertEqual(sorted(k for k in NEIGHBOURS if k not in seen), [], seen)
        # the boundaries of the new routes: cutflow design and counts, tag-and-probe, detector calibration, simcal vs ML
        expected = {"r4-cutflow-1": "hep-measurement", "r4-cutflow-2": "hep-statistics", "r4-cutflow-3": "hep-computing",
                    "r4-eff-nb-1": "hep-detector", "r4-simcal-nb-2": "hep-detector", "r4-simcal-nb-1": "hep-statistics"}
        for cid, owner in expected.items():
            with self.subTest(case=cid):
                self.assertEqual(self.cases[cid]["expected_primary"], owner)


class StepZeroHelp(unittest.TestCase):
    def test_every_tool_prints_help(self):
        tools = sorted(table_tools(), key=lambda t: (t[0], t[1] or ""))
        scripts = sorted({s for s, _ in tools})
        for script in scripts:
            with self.subTest(script=script):
                cp = subprocess.run([sys.executable, str(PLUGIN / script), "--help"], capture_output=True, text=True,
                                    timeout=120, cwd=str(PLUGIN))
                self.assertEqual(cp.returncode, 0, cp.stderr[-500:])
                self.assertTrue(cp.stdout.strip(), "empty --help")
        for script, sub in tools:
            if sub is None or (script, sub) not in ROUTES:
                continue  # a bare word that is not a subcommand (a label, a file name) has a route on the script
            with self.subTest(script=script, sub=sub):
                cp = subprocess.run([sys.executable, str(PLUGIN / script), sub, "--help"], capture_output=True,
                                    text=True, timeout=120, cwd=str(PLUGIN))
                self.assertEqual(cp.returncode, 0, cp.stderr[-500:])


def frozen_lists() -> tuple[list, list]:
    """(all Step 0 default tools, the first 10 to migrate) from the record's "## Step 0 default tools" section."""
    text = RECORD.read_text(encoding="utf-8")
    sec = text.split("## Step 0 default tools", 1)[1].split("\n## ", 1)[0]
    parts = re.split(r"(?m)^### ", sec)
    lists = {}
    for part in parts[1:]:
        title = part.splitlines()[0].strip()
        items = []
        for m in re.finditer(r"(?m)^\d+\. `([^` ]+\.py)(?: ([a-z][a-z0-9-]*))?`", part):
            items.append((m.group(1), m.group(2)))
        lists[title] = items
    return lists.get("All", []), lists.get("First 10 to migrate", [])


@unittest.skipUnless(RECORD.is_file(), "development record not present (upload package)")
class FrozenStepZeroTools(unittest.TestCase):
    def test_frozen_tools_stay_routed(self):
        frozen, first = frozen_lists()
        self.assertTrue(frozen)
        routed = default_tools()
        self.assertEqual(sorted(t for t in frozen if t not in routed), [])
        self.assertEqual(len(set(frozen)), len(frozen))

    def test_first_ten(self):
        frozen, first = frozen_lists()
        self.assertEqual(len(first), 10)
        self.assertEqual(len(set(first)), 10)
        self.assertEqual(sorted(t for t in first if t not in frozen), [])


if __name__ == "__main__":
    unittest.main()

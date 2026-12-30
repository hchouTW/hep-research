"""Shipped text never states a review-capability claim more strongly than assets/claims.json holds it (paper-quality
RV2 item 4).

1. A shipped line that calls something evaluated-scope must name a claim that claims.json holds in that state.
2. Every evaluated-scope claim of claims.json has a support-matrix row, and every matrix row naming a claim id states
   that claim's present state.
3. A line of the plugin README, a hep-review page or a top-level docs page that says a capability is "evaluated on" or
   "evaluated for" something (present tense) must name a claim that claims.json holds as evaluated-scope (T9 F1).
History (CHANGELOG.md, VALIDATION.md), development records (docs/dev/), tests and evals are not shipped statements."""
from __future__ import annotations

import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SKILL = ROOT / "skills" / "hep-review"
CLAIMS = SKILL / "assets" / "claims.json"
MATRIX = SKILL / "references" / "support-matrix.md"

# A statement that something IS evaluated-scope (not the state's name in a list of states or a transition rule).
STATEMENT = re.compile(r"\*\*evaluated-scope\*\*|\b(?:is|are|now|remains?|stays?)\s+\**evaluated[- ]scope"
                       r"|evaluated[- ]scope\**\s+(?:for|only|on|at|\()|\|\s*\**evaluated[- ]scope", re.I)
FORMER = re.compile(r"\bwas\s+\**evaluated[- ]scope", re.I)
# A present-tense claim phrased as "evaluated on/for ..." (README.md:40 at a5231c67d said "evaluated on multi-step
# statistics reviews" while the claim was needs-reassessment).
EVALUATED_ON = re.compile(r"\bevaluated\s+(?:on|for)\b", re.I)
FORMER_ON = re.compile(r"\b(?:was|were|had been)\s+evaluated\s+(?:on|for)\b", re.I)


def shipped_files() -> list[Path]:
    files = [ROOT / "README.md", ROOT / "docs" / "capability-map.json"]
    files += sorted((ROOT / "skills").rglob("*.md"))
    files += sorted(p for p in (ROOT / "docs").glob("*.md"))
    return [p for p in files if p.is_file()]


def evaluated_on_files() -> list[Path]:
    files = [ROOT / "README.md"] + sorted(SKILL.rglob("*.md")) + sorted((ROOT / "docs").glob("*.md"))
    return [p for p in files if p.is_file()]


def claim_keywords(claim: dict) -> set[str]:
    """How a text names a claim: its id, the id without the skill prefix, and that without its domain word."""
    cid = claim["id"]
    tail = cid.split("/", 1)[-1]
    words = {cid.lower(), tail.lower()}
    if "-" in tail and tail.split("-", 1)[1].lower() != "review":  # "review" alone names no claim
        words.add(tail.split("-", 1)[1].lower())
    return words


def statement_problems(text: str, claims: list[dict], where: str) -> list[str]:
    problems = []
    for n, line in enumerate(text.splitlines(), 1):
        scrubbed = FORMER.sub("", line)
        if not STATEMENT.search(scrubbed):
            continue
        low = line.lower()
        named = [c for c in claims if any(k in low for k in claim_keywords(c))]
        if not named:
            problems.append(f"{where}:{n}: calls something evaluated-scope without naming a claim of claims.json")
        elif not any(c["state"] == "evaluated-scope" for c in named):
            problems.append(f"{where}:{n}: calls {', '.join(c['id'] for c in named)} evaluated-scope; claims.json holds "
                            f"{', '.join(c['state'] for c in named)}")
    return problems


def evaluated_on_problems(text: str, claims: list[dict], where: str) -> list[str]:
    problems = []
    for n, line in enumerate(text.splitlines(), 1):
        if not EVALUATED_ON.search(FORMER_ON.sub("", line)):
            continue
        low = line.lower()
        named = [c for c in claims if any(k in low for k in claim_keywords(c))]
        if not any(c["state"] == "evaluated-scope" for c in named):
            states = ", ".join(f"{c['id']} is {c['state']}" for c in named) or "names no claim of claims.json"
            problems.append(f"{where}:{n}: says 'evaluated on/for' as a present claim; {states}")
    return problems


def matrix_problems(matrix: str, claims: list[dict]) -> list[str]:
    rows = [line for line in matrix.splitlines() if line.startswith("|")]
    problems = []
    for c in claims:
        mine = [r for r in rows if f"`{c['id']}`" in r]
        if c["state"] == "evaluated-scope" and not mine:
            problems.append(f"{c['id']}: evaluated-scope in claims.json but missing from the support matrix")
        for r in mine:
            if f"**{c['state']}**" not in r:
                problems.append(f"{c['id']}: support-matrix row does not state **{c['state']}**")
    return problems


class ClaimStatements(unittest.TestCase):
    def setUp(self):
        self.claims = json.loads(CLAIMS.read_text("utf-8"))["claims"]

    def test_shipped_text_states_no_claim_beyond_claims_json(self):
        problems = []
        for path in shipped_files():
            problems += statement_problems(path.read_text("utf-8"), self.claims, str(path.relative_to(ROOT)))
        self.assertEqual(problems, [])

    def test_no_present_evaluated_on_claim_beyond_claims_json(self):
        problems = []
        for path in evaluated_on_files():
            problems += evaluated_on_problems(path.read_text("utf-8"), self.claims, str(path.relative_to(ROOT)))
        self.assertEqual(problems, [])

    def test_evaluated_on_check_catches_the_readme_phrasing(self):
        stale = [{"id": "hep-review/statistics-multi-step", "state": "needs-reassessment"}]
        live = [{"id": "hep-review/statistics-multi-step", "state": "evaluated-scope"}]
        line = "| `hep-review` | a report that never claims more than its tier (evaluated on multi-step statistics reviews) |"
        self.assertTrue(evaluated_on_problems(line, stale, "t"))
        self.assertFalse(evaluated_on_problems(line, live, "t"))
        self.assertTrue(evaluated_on_problems("Code review is evaluated for physics code.", live, "t"))
        for text in ("The multi-step claim was evaluated on multi-step statistics reviews (now needs-reassessment).",
                     "| hep-review | report (claims and their states: the support matrix) |"):
            self.assertFalse(evaluated_on_problems(text, stale, "t"), text)

    def test_support_matrix_lists_every_claim_in_its_state(self):
        self.assertEqual(matrix_problems(MATRIX.read_text("utf-8"), self.claims), [])

    def test_the_checks_catch_stale_and_missing_statements(self):
        stale = [{"id": "hep-review/statistics-multi-step", "state": "needs-reassessment"}]
        live = [{"id": "hep-review/statistics-multi-step", "state": "evaluated-scope"}]
        for text in ("Evaluated-scope only for multi-step statistical analyses at R2.",
                     "Today hep-review is **evaluated-scope** for multi-step statistical analyses.",
                     "| Recorded review | hep-review | evaluated-scope (macOS): multi-step statistical analyses |"):
            self.assertTrue(statement_problems(text, stale, "t"), text)
            self.assertFalse(statement_problems(text, live, "t"), text)
        self.assertTrue(statement_problems("Code review is evaluated-scope.", live, "t"))
        for text in ("States: experimental, pilot-checked-scope, evaluated-scope, needs-reassessment, retired.",
                     "| multi-step | **needs-reassessment** (was evaluated-scope) |",
                     "evaluated-scope needs a held-out evaluation"):
            self.assertFalse(statement_problems(text, stale, "t"), text)
        self.assertTrue(matrix_problems("| other row | **evaluated-scope** |", live))
        self.assertFalse(matrix_problems("| x (`hep-review/statistics-multi-step`) | **evaluated-scope** |", live))
        self.assertTrue(matrix_problems("| x (`hep-review/statistics-multi-step`) | **evaluated-scope** |", stale))


if __name__ == "__main__":
    sys.exit(unittest.main())

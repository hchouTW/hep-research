# Lane `skeleton`: hand-over

Commit: the head of the branch `technical-reports/skeleton`. Paths are relative to the plugin root.

## Files

| File | Content |
|---|---|
| `skills/hep-authoring/assets/paper/technical-report-skeleton.tex` | the skeleton, 185 lines, 5.7 kB |
| `tests/skills/hep_authoring/test_technical_report_skeleton.py` | its test, 6 test functions |

- Chapters: summary; question and scope; shared inputs and method; first main result; the results together, open points and next steps; appendix with input values.
- Items: `\label{item:r1:<item-id>}` for the seven ids, in running text, no headings.
- Whole-work report: lines with the prefix `%W `. Removing the prefix adds parts and deletes none: trust and failed checks in the summary, date or commit in the scope, "What was corrected", "What is not done", and the appendices for variants, derivations, requests, replaced values and files.
- Chinese: one commented line, `\documentclass[11pt]{ctexart}`, used in place of the `article` line.

## Tests

Python 3.13, TeX Live 2026, login node.

| Test | Result |
|---|---|
| new test with TeX | 6 passed (107 subtests) |
| new test without TeX on `PATH` | 3 passed, 3 skipped |
| `test_paper_skeleton.py`, `test_venues_and_sources_com4.py` | 14 passed, 1 skipped (Graphviz `dot` is not installed); `test_compiled_bibliography_shows_an_eprint` passed |

The compile tests also fail on a missing character, an undefined or repeated label and an overfull line. The first pages of the English and Chinese versions, and all pages of both whole-work versions before the last spacing change, were looked at. `thesis-skeleton-zh.tex` is unchanged (SHA-256 `8b78234c...0a2a2`). The full suite and the static tools were not run.

## Lines for shared files

- `CHANGELOG.md`, `## Unreleased`: "hep-authoring: `assets/paper/technical-report-skeleton.tex`, a LaTeX skeleton for technical reports, with commented parts for a report on a whole piece of work and for Chinese (`ctex`, XeLaTeX)."
- `docs/reference-inventory.md` and its JSON: regenerate.
- The skeleton points to `references/technical-reports.md`, which comes from the lane `rules`; that file should link the skeleton.

## Open points

1. `check_manuscript.py` reports `[VALUE NEEDED` and `[CITATION NEEDED`, but not `[WARRANT NEEDED` (`TODO_RE`). A leftover `WARRANT` marker is therefore not found. No existing script may change in Phase A, so this is a candidate for Phase B; until then the writer searches for it by hand.
2. `check_manuscript.py` also reports markers in comments. `%W` lines that are left in a single-topic report are reported; the header of the skeleton says to delete them.
3. Traditional Chinese: without system fonts `ctex` falls back to Fandol, which lacks for example 決 (U+6C7A) in the regular and bold Song fonts; the character is then missing in the PDF, with only a line in the log. The skeleton says so. The test uses Simplified characters. A trial with `\setCJKmainfont{bsmi00lp.ttf}` (in TeX Live) showed all Traditional characters tried, but has no Simplified ones and no bold. `latex-venue-setup.md` could name such a font; this lane does not own it.

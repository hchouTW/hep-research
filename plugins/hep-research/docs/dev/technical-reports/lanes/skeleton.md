# Lane `skeleton`: hand-over

Commit: the head of the branch `technical-reports/skeleton`. Paths are relative to the plugin root.

## Files

| File | Content |
|---|---|
| `skills/hep-authoring/assets/paper/technical-report-skeleton.tex` | the skeleton, 196 lines, 6.3 kB |
| `tests/skills/hep_authoring/test_technical_report_skeleton.py` | its test, 8 test functions |

- Chapters: summary; question and scope; shared inputs and method; first main result; the results together, open points and next steps; appendix with input values.
- Items: `\label{item:r1:<item-id>}` for the seven ids, in running text, no headings.
- Whole-work report: lines with the prefix `%W `. Removing the prefix adds parts and deletes none: trust and failed checks in the summary, date or commit in the scope, "What was corrected", "What is not done", and the appendices for variants, derivations, requests, replaced values and files.
- Chinese: one commented line, `\documentclass[11pt]{ctexart}`, used in place of the `article` line. Simplified keeps the `ctex` defaults.
- Traditional Chinese: four more commented lines, with the font `bsmi00lp.ttf` (decision of the maintainer, 2026-12-31) and the Traditional forms of the built-in names. `ctexart` has the key `bibname` but not `refname` or `algorithmname`; the names for table, abstract and index are the same in both scripts.
- Appendix tables use `[H]` (`float`), so that they stay under their headings.

## Tests

Python 3.13, TeX Live 2026, login node.

| Test | Result |
|---|---|
| new test with TeX | 8 passed (143 subtests) |
| new test without TeX on `PATH` | 4 passed, 4 skipped |
| `test_paper_skeleton.py`, `test_venues_and_sources_com4.py` | 14 passed, 1 skipped (Graphviz `dot` is not installed); `test_compiled_bibliography_shows_an_eprint` passed |

- The compile tests also fail on a missing character, an undefined or repeated label and an overfull line.
- The headings test was tried with three mutations on a copy (one heading deleted each: "Shared inputs and method", "What was corrected", "Files"); it failed each time.
- All pages of the English, Simplified and Traditional versions, single-topic and whole-work, were looked at.
- By hand, not in the test: a `longtable` with 80 rows in place of the input table breaks over pages, in English and in the Traditional whole-work version. Its `\caption` and `\label` must stand before `\endfirsthead`; in a head that repeats (`\endhead`) the label is defined several times.
- `thesis-skeleton-zh.tex` is unchanged (SHA-256 `8b78234c...0a2a2`). The full suite and the static tools were not run.

## Lines for shared files

- `CHANGELOG.md`, `## Unreleased`: "hep-authoring: `assets/paper/technical-report-skeleton.tex`, a LaTeX skeleton for technical reports, with commented parts for a report on a whole piece of work and for Chinese (`ctex`, XeLaTeX)."
- `docs/reference-inventory.md` and its JSON: regenerate.
- The skeleton points to `references/technical-reports.md`, which comes from the lane `rules`; that file should link the skeleton.

## Open points

1. `check_manuscript.py` reports `[VALUE NEEDED` and `[CITATION NEEDED`, but not `[WARRANT NEEDED` (`TODO_RE`). A leftover `WARRANT` marker is therefore not found. No existing script may change in Phase A, so this is a candidate for Phase B; until then the writer searches for it by hand.
2. `check_manuscript.py` also reports markers in comments. `%W` lines that are left in a single-topic report are reported; the header of the skeleton says to delete them.
3. `bsmi00lp.ttf` has no bold and no italic; both are computed (`AutoFakeBold`, `AutoFakeSlant`). It draws 強 (U+5F37) and 說 (U+8AAA) in the forms 强 and 説. It lacks many Simplified characters, so the two scripts cannot be mixed with it. Only the characters of the test were checked; the skeleton tells the writer to look for "Missing character" in the log.
4. `latex-venue-setup.md` does not name this font, and `thesis-skeleton-zh.tex` still uses the `ctex` default, so a Traditional thesis can lose characters such as 決. This lane owns neither file.

## Corrected after the first look

Tables of checks, variants, requests and replaced values wrap their text (`array`, column type `L`); comments say when the
input appendix can be left out and where "not independently reviewed" stands; the summary names the case of its numbers.

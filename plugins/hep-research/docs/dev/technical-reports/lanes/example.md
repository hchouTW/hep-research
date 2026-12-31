# Hand-over: lane `example`

Branch `technical-reports/example`: 878b58f34, and the review corrections in the commit that last changes this file.

## Files

All in `skills/hep-authoring/examples/technical-report/`: `README.md`, `report.tex` (5 pages, the last with the references only; three main results:
`formula`, `value`, `neglected`), `results-only.tex`, `what-is-lost.md`, `report_numbers.py` (standard library only),
`report_numbers.json`, `tool-output/` (five recorded runs of `neutrino_oscillation.py`; commands in the README).

## Checks

| Check | Result |
|---|---|
| `report_numbers.py --check`, Python 3.13 and 3.12 | passed: JSON current, every computed number found in the LaTeX files, five recorded probabilities equal within 1e-12 (largest difference 6.7e-16) |
| Reverse check, by hand | every decimal number in `report.tex` is a script output, a rounding of one, an input or an equation or table number |
| pdfLaTeX, TeX Live 2026 | both files compile, no overfull box, no undefined reference; all pages looked at |
| Labels | 3 x 7 `item:<result-id>:<item-id>`, each once |
| Length | before the appendix 1,313 words and 104 inline formulas by texcount; table cells not counted |
| Sources | PDG 2026 review (Eqs. 14.34, 14.39, 14.43, 14.58, Table 14.7 also as an image), arXiv:0905.1903 and hep-ph/0302026 opened and the cited places read; bibliographic data from INSPIRE and pdg.lbl.gov |
| `tools/check_layering.py`, full plugin | **not completed**: stopped at 90 s on the login node |
| `tools/check_layering.py --root` on a copy with only this example and the profiles | no violation in the example; control with a script that runs `neutrino_oscillation.py`: found (`path-load`) |
| `tools/check_packaging.py` | **not completed**: stopped at 90 s, no result |
| `check_wiring.py`, `check_host_neutral.py`, test suites | not run |
| Reading as a newcomer (`report-requirements.md`, section 6) | done by the author and by the reviewer of the lane |

## Review corrections

One major and six minor findings, all applied. Recomputed in `report_numbers.py`; every value agrees with the reviewer's.

| Quantity | Value |
|---|---|
| Overlap at 1 GeV, packet 1e-15 m: d^2/8 sigma^2, change of P | 0.33, 0.058 |
| Same with 1e-14 m: change of P | 0.0007 |
| Location at 1 GeV, 1 km: change of P | 0.003 |
| Three-flavour value above two-flavour value | 1.3 to 1.9 GeV, at most 0.03 at 1.54 GeV |
| Error of theta23 at 4 GeV | +0.002, -0.003 |

One argument differs from the review: |E2-E1| of order dm^2/2E holds for a parent decaying at rest, not in flight. For a
forward 4 GeV neutrino from pion decay in flight (Lorentz factor 67) the energy difference is about 5,000 times larger; the
time deviation is smaller by about 2 x 67^2 = 9,000, so the product keeps the size stated. The report says it this way.

## Lines for shared files

- `skills/hep-authoring/examples/README.md`, table:
  `| [technical-report/](technical-report/README.md) | writing, not diagrams: a short complete technical report (neutrino oscillation), its results-only version, what a reader cannot recover from that, and the script behind the numbers |`
- `skills/hep-authoring/README.md`, folder tree: `├── technical-report/`; `examples/` row: add "a complete technical report beside its results-only version (`technical-report/`)".
- `references/technical-reports.md` (lane `rules`): link `../examples/technical-report/README.md` as an example to read only when needed.
- `CHANGELOG.md`, Unreleased: `- hep-authoring: worked example of a technical report in examples/technical-report/, with the script report_numbers.py that computes its numbers.`
- Test, proposed for `tests/skills/hep_authoring/`: run `report_numbers.py --check` and expect exit 0; run the README commands
  and compare `probabilities` with `tool-output/` within 1e-12 (needs NumPy).
- `tools/skill_scripts.py` skips `examples/`: no entry needed there.

## Open points

- Run the two unfinished tools and the suites as jobs.
- The matter effect and the inverted ordering are named as not done in the report.
- The PDG parameters are those of the 2026 edition and are part of the example; a later edition does not make it wrong.

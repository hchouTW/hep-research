# Worked example: a short technical report

One small finished work, two-flavour neutrino oscillation in vacuum (muon to tau), written as a complete technical
report and once more with the results only. Read the two side by side; the rules behind the report are those for
technical reports in hep-authoring. The baseline and the energies are chosen for illustration and describe no named experiment.

| File | Content |
|---|---|
| `report.tex` | the report: three main results (a derivation, its values, the size of the neglected effects), each with the seven items; labels `item:<result-id>:<item-id>` mark where an item stands |
| `results-only.tex` | the same results without the way to them; a contrast, not a model |
| `what-is-lost.md` | what a reader cannot recover from the results-only version |
| `report_numbers.py` | computes every calculated number of the report (Python standard library only) |
| `report_numbers.json` | its output |
| `tool-output/` | recorded output of a second program, `skills/hep-theory/scripts/neutrino_oscillation.py` |

Things to look at: the summary gives the answer and the limit that could overturn it; assumptions are tested with
numbers; values that are assumed are called so; the checks say what they do not test; what was not done is listed.

## Reproduce

From this folder, `python3 report_numbers.py` prints the numbers. `python3 report_numbers.py --check` also compares them
with `report_numbers.json`, searches for each of them in the LaTeX files and compares the probabilities with
`tool-output/`. The search takes a number found anywhere in the file: a value in the wrong place is not caught. The report
compiles with pdfLaTeX (two runs).

## The recorded output

The example does not run the second program; it only reads the output recorded from these commands, given from the plugin
root (needs NumPy):

```bash
for E in 1 2.6 4 10; do
  python3 skills/hep-theory/scripts/neutrino_oscillation.py --theta12 0 --theta13 0 --theta23 43.3 --delta-cp 0 \
    --dm21 0 --dm31 2.513e-3 --baseline-km 1300 --energy-gev $E --vacuum > E${E}GeV.json
done
python3 skills/hep-theory/scripts/neutrino_oscillation.py --theta12 33.68 --theta13 8.56 --theta23 43.3 --delta-cp 212 \
  --dm21 7.49e-5 --dm31 2.513e-3 --baseline-km 1300 --energy-gev 4 --vacuum > E4GeV-three-flavours.json
```

With `theta12 = theta13 = 0` and `dm21 = 0` the program reduces to two flavours, with `theta23` as the mixing angle and
`dm31` as the splitting. The files keep the program's label `unvalidated`.

| E [GeV] | second program, mu to tau | `report_numbers.py` | largest difference allowed |
|---|---|---|---|
| 1 | 0.703179 | 0.703179 | 1e-12 |
| 2.6 | 0.996039 | 0.996039 | 1e-12 |
| 4 | 0.736531 | 0.736531 | 1e-12 |
| 10 | 0.161178 | 0.161178 | 1e-12 |
| 4, three flavours | 0.683 | 0.683 | 1e-12 |

The differences found are below 1e-15. Both programs evaluate the same equation, so this checks the calculation, not the
derivation.

# Follow-ups of the hep-measurement strengthening task

- **Comparison gate and `radiative_level` (OQ-7).** `contracts/comparison/gate.py` does not read the field, and nothing judges its value in a prediction or dataset-record.
- **Loose match of `unresolved_inputs` (WP-0 review, finding 5).** `_listed` in `contracts/validate.py` accepts the bare key as a word in any entry. With keys such as `test` or `sample`, an unlisted missing marker can count as listed. A stricter match needs its own check against existing artifacts.
- **Pointer in hep-detector (WP-B review, B-10).** `skills/hep-detector/references/nuclear-interactions-in-detector-material.md` line 7 points to "Nuclei and isotopes" of `correction-chain.md`; the survival text is now under "Survival in the material".

# WP-G: review findings

Reviewer: a fresh-context agent that did not write the package, on commit `faa780ed4`. 0 critical, 2 major, 8 minor. Every finding was checked first; none is disputed. All fixes are in commit `9f7f17ec5`; the follow-ups, the log and this file are in the commit after it.

| Finding | Rank | Verified how | Disposition |
| --- | --- | --- | --- |
| G-1 radiation does not only lower the true Q^2 | major | four-vectors: a lepton that loses 20% to a collinear photon after the scattering gives measured 46.3 for true 57.9 GeV^2 | fixed: both directions and both limits, the maximum derived; the DIS page says that input is needed outside the measured range, in particular below it; tests with four-vectors and a scan of both limits |
| G-2 wrong program called discontinued | major | arXiv:2604.04765 p. 33 (HERACLES, DJANGO6); Yellow Report p. 255 (update of DJANGOH); arXiv:2409.03691 p. 11 | fixed: name corrected, the difference stated |
| G-3 changelog entry splits that of WP-B | minor | diff against the branch point | fixed: moved below it |
| G-4 COMPASS radiative number | minor | arXiv:1503.08935, Table 1 | fixed: an uncertainty of 1e-4 to 1e-3 from the corrections |
| G-5 content of c_QED | minor | arXiv:2403.10109, Section 4 | fixed: lepton charges, the cut, and what the division gives |
| G-6 beam-energy dependence of sigma_r | minor | bracket of hep-theory's page divided by Y_+ | fixed: the F_L and x F_3 terms; computed test |
| G-7 units of K | minor | (hbar c)^2 of `core/constants` | fixed: one sentence, link to the owner page; computed test |
| G-8 reversed statements survive the tests | minor | the reviewer's 22 variants repeated | fixed: all statements named in the finding are tested, most by calculation, and so are blanks around a level. See the log for the three variants that stay uncaught |
| G-9 repetition | minor | text search | fixed: the paragraph links hep-theory's table; the sentence on size and uncertainty is left once in hep-theory and once in hep-detector (not edited here). The page has 24,327 bytes |
| G-10 pointer and wording in hep-detector; differences from Part B | minor | read lines 78 to 85 of the page | follow-up added; list in the log |

First full run at `faa780ed4`: a subprocess call without a time limit in the new test module; `timeout=120` added in `9f7f17ec5`.

## Re-review of `cee1c9c73`

0 critical, 0 major, 4 minor. G-1 to G-10 are resolved. Fixed by the coordinator, without another review.

| Finding | Disposition |
| --- | --- |
| N-1 "DJANGOH is another matter" is too strong: arXiv:2409.03691 cites the DJANGO6 paper for it, and it uses HERACLES | fixed: "sources differ on the successor" |
| N-2 Q^2, x and y not defined for the factor xi/zeta | fixed: computed from the beam energy and the scattered lepton |
| N-3 the stopping rule of the iteration was lost in the cut | fixed: back on the DIS page |
| N-4 two inaccuracies in the list of differences from Part B, one repeated in the follow-up | fixed |

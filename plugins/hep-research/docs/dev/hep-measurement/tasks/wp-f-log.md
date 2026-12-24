# WP-F execution log

Card: `tasks/wp-f.md`, registered with SHA-256 `a070d4d3b33e62bbf260c93de566fbcb92de6fc7eeab627d474eaf551da1ecac` before any check it judges.
Branch point: `6c096bff6`; snapshot `<work root>/wp-f/snapshots/base.json`.

## Read level of the five papers

Source record: `citations/item-6.literature-record.json`, made from `citations/item-6-input.json` with `manage_literature.py`. All reading on 2026-12-24. The downloads are in `<work root>/wp-f/sources/` and are not committed.

| Paper | Level | Copy | Result for the plugin |
| --- | --- | --- | --- |
| Linsley 1975 | abstract | closed; no open copy in OpenAlex and Semantic Scholar | the page marks it `to-verify` |
| Sommers 2001 | full text | arXiv v1 | dipole formula and exposure formula agree; one citation removed |
| Billoir and Deligny 2008 | full text | arXiv v2 | joint fit agrees; the reason for fixing L is now on the page |
| Ahlers and Mertsch 2017 | Secs. 1, 2, 3.2, 3.3, 5 and Appendix A | arXiv v1 | agrees |
| Sullivan 1971 | abstract | closed; publisher HTTP 403, ADS scan behind a human verification, NTRS record without a file | formula derived and tested; attribution stays `to-verify` |

The publisher page of Linsley offered the article through the institute's subscription. It was not opened: the assignment allows open copies only. INSPIRE confirms the two references that Part B left open: JCAP 02 (2008) 009 and Prog. Part. Nucl. Phys. 94 (2017) 184-216.

## Statements against the texts

- **Sommers, dipole.** `d = 3 sum(u/omega) / sum(1/omega)` is the estimator of Sec. 3 (p. 9). It needs exposure everywhere (pp. 4 and 20). Supported.
- **Sommers, partial sky.** The page cited the paper for the joint fit. The paper says the opposite: without full exposure no multipole moment can be measured, and only a fit under an assumed form is possible (p. 4; p. 20). The citation is removed from that sentence.
- **Billoir and Deligny, growth.** Errors grow exponentially with L if the exposure is zero somewhere (abstract; Sec. 5.1, more than a factor 2 per order for a_10; Fig. 4). If the exposure is only non-uniform, they level off (Sec. 5.3, Fig. 6; Sec. 7). The page therefore names the unseen part of the sky as the condition.
- **Billoir and Deligny, choice of L.** The paper does not ask for L to be fixed before looking. It proposes a likelihood ratio that gives a likely minimum of L and says that the data cannot give a maximum (Sec. 5.5, p. 18). "Before looking" is the rule of the page. The reason on the page is the part that the paper supports.
- **Ahlers and Mertsch, data-driven exposure.** The methods cannot see a variation with declination alone, the dipole along the rotation axis included (Sec. 2.1, Eqs. 10 to 13; Sec. 2.2). Supported. "Reduces large-scale structure" is a little stronger than the paper, which says "can have a significant effect on the observation of large-scale features" (p. 13). Not changed.
- **Ahlers and Mertsch, first harmonic.** Eq. 25 is the page's `r = d_perp <cos delta>` for a mean over equal steps in sin(delta). The paper adds that most experiments do not correct for it. The Compton-Getting factor (2 + Gamma) v/c is Eq. 60; Sommers gives the same (p. 5).
- **Linsley, amplitude limit of `anisotropy.py`.** Only a secondary source could be read: arXiv:1103.2721, Eq. 18. It integrates the Rice density over the true amplitude from zero and normalizes it, so it is a posterior with a flat prior in the amplitude. The script gives a Neyman limit, constrained at the expected limit. Both hold for any ratio of amplitude and noise, so the abstract's objection to the small-fluctuation solution does not hit the script. For 95% and an observed amplitude of 1, 2, 3 and 5 standard deviations the older limit is 2.41, 3.41, 4.49 and 6.55, the script's construction 2.52, 3.45, 4.51 and 6.56 (computed here from the two definitions).
- **Linsley, weights.** arXiv:1103.2721 (p. 11) calls the exposure weights a modification of the classical analysis and cites other papers for them. Whether Linsley has them is not known.

## Two coaxial discs

- **Derivation.** For an isotropic flux from one side, `G = L^2 int dA1 int dA2 / d^4` with d the distance of the two points. For a point at distance a from the axis, `int dA2 L^2/d^4 = (pi/2) [1 - (a^2 + L^2 - R2^2)/S(a^2)]` with `S(u)^2 = (u + L^2 - R2^2)^2 + 4 L^2 R2^2`. The second term is dS/du. Integrating `pi du` from 0 to R1^2 gives `(pi^2/2) [R1^2 + S(0) - S(R1^2)]`, with S(0) = R2^2 + L^2 and `S(R1^2)^2 = (R1^2 + R2^2 + L^2)^2 - 4 R1^2 R2^2`: the formula of the page.
- **Monte Carlo** (200,000 tracks, seed 20261224): (0.2, 0.15, 0.3) 0.06050 +- 0.00032 against 0.06069; (1, 1, 0.5) 6.014 +- 0.011 against 6.017; (0.3, 1, 1) 0.4354 +- 0.0010 against 0.4341.
- **Overlap integral**, four geometries: relative difference at most 1e-9.
- **Published number.** 0.4367 cm^2 sr for radii 0.95 cm and distance 4.08 cm (Caltech SRL Internal Report 84, p. 8), integrated there from an overlap area that the report attributes to Sullivan (p. 6). The page's formula gives 0.43672. This makes the attribution plausible and does not prove it.

## Criteria of the card

Met: the source records; the byte limits; the growth with a hole (steps 2.32, 2.52, 2.68, 2.78, 2.84); the levelling off without one (1.020); the leakage at L = 2 (below 1e-13); the discs.

**Not met as registered, two items.** The card is unchanged and no band was moved. The tests check something else in their place, chosen after the run.

1. **Dipole from a pure quadrupole at L = 1, band 0.04 to 0.06.** The tool gives 0.206. An independent weighted fit in one dimension gives 0.206 as well, so the tool is right for the sky as printed in the paper. In the units of the paper (a_10) it is 0.119, not about 5%. The other number of the paper for the same sky, 8 of 1000 samples accepted at -2 ln(lambda) < 11.07, also needs a quadrupole 2.4 times weaker than the printed one, and then a_10 is 0.050. The two results of the paper agree with each other and not with its formula, if the angle is counted from the pole. The page quotes no size. The test compares the tool with the independent fit.
2. **`lmax-sensitivity` silent at the right L.** The check takes the smaller p of the refits at L - 1 and L + 1. At L = 2 the refit at L = 1 is wrong on purpose and moves the dipole (p = 1e-27), so the warning fires although L = 2 is right. The refit at L = 3 does not move it (p = 1). The page now says which refit means what. With 1000 events and L = 1 the false dipole of 0.206 gives p = 0.70 and no warning, hence "silence is no proof".

## Tests

`test_anisotropy_and_acceptance_sources.py`, 8 tests. Each fails on at least one of 19 broken variants, none committed, and every variant is detected:

- `cosmic-ray-measurements.md`: growth for any non-uniform exposure (the wording of Part B); linear growth; no leakage; another condition of the tool; the meanings of L + 1 and L - 1 exchanged; silence as proof; the mark at Linsley removed.
- `correction-chain.md`: factor pi^2; plus sign before the root; 2 instead of 4 in the root; L missing in the root; wrong limit at L = 0; condition on the flux removed; "confirmed" instead of `to-verify`.
- Record: Linsley at `full-text`; an unknown read level.
- Test code: an exposure without a hole; another quadrupole; no cosine law in the Monte Carlo.

## For Part B

- Proposal 2 says that "with non-uniform exposure or unseen regions of sky" the variance blows up. The paper limits this to unseen regions. The page follows the paper.
- Proposal 3 calls `lmax-sensitivity` "the check that L was fixed well". It can show that L is too low. It fires at a right L as well, and it cannot confirm one.

## Checks before the review, at `7803b81ef`

Exit code 0 each: `check_layering.py`, `check_naming.py`, `check_wiring.py --since 6c096bff6`, `reference_inventory.py --check`, `skill_scripts.py --check`, `check_packaging.py`, `check_routing_static.py`, `measure_entrypoints.py`, `lint_task.py`; the modules `test_method_references`, `test_reference_links` (three), `test_routing_tables`, `test_one_owner_per_topic_x2`, `test_doc_consistency`, `test_skill_scripts`, `test_subprocess_timeouts`, `test_reference_overlap_error`, `test_sky_anisotropy`, all of `tests/skills/hep_citations`, the anisotropy, acceptance, weight and rare-signal modules of hep-measurement, and the new module. Snapshot: identical (`<work root>/wp-f/snapshots/head.json`).

Bytes: `cosmic-ray-measurements.md` 24,294 to 24,508 (+214 of 220; 68 below the soft limit); `correction-chain.md` 22,944 to 23,107 (+163); `SKILL.md` and the guide unchanged.

Open: the full suites (C1, C2), the independent review (C13), and the two criteria of the card that are not met as registered.

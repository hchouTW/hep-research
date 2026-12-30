# WP-F execution log

Card: `tasks/wp-f.md`, registered with SHA-256 `a070d4d3b33e62bbf260c93de566fbcb92de6fc7eeab627d474eaf551da1ecac` before any check it judges.
Branch point: `6c096bff6`; snapshot `<work root>/wp-f/snapshots/base.json`.

## Read level of the five papers

Source record: `citations/item-6.literature-record.json`, made from `citations/item-6-input.json` with `manage_literature.py`. All reading on 2026-12-24. The downloads are in `<work root>/wp-f/sources/` and are not committed.

| Paper | Level | Copy | Result for the plugin |
| --- | --- | --- | --- |
| Linsley 1975 | abstract | closed; no open copy found in OpenAlex, Semantic Scholar and NTRS | the page marks it `to-verify` |
| Sommers 2001 | full text | arXiv v1 | dipole formula and exposure formula agree; one citation removed |
| Billoir and Deligny 2008 | full text | arXiv v2 | joint fit agrees; the reason for fixing L is now on the page |
| Ahlers and Mertsch 2017 | in part: Secs. 1, 2.1 to 2.4, 3.2, most of 3.3, the starts of Sec. 5 and Appendix A | arXiv v1 | agrees |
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

**Not met as registered, two items.** Neither counts as passed. The author approved a replacement for each on 2026-12-24 (`approvals.md`); both were chosen after the results were seen. See "Card registered again".

1. **Dipole from a pure quadrupole at L = 1, band 0.04 to 0.06. Not met, replaced.**
   - The tool gives 0.206. An independent weighted fit in one dimension gives 0.206 as well, so the tool is right for the sky as printed in the paper.
   - The card applied the paper's 5% to the dipole d. The paper does not name the quantity ("an artefact amplitude of about 5%", Sec. 5.5); its units and its Fig. 8 fit a_10, not d, and d is sqrt(3) larger. Read this way, the band could not be met even if the paper were right. In units of a_10 the result is 0.119, not about 5%.
   - The paper also has 8 of 1000 samples accepted at -2 ln(lambda) < 11.07. That needs a quadrupole 2.4 times weaker than the printed one, and then a_10 is 0.0525 (0.053 by maximum likelihood). So the two results of the paper agree with each other and not with its formula.
   - An angle not counted from the pole does not explain it. With the axis tilted by 50 to 60 degrees the dipole is near 0.05 in the same units, but -2 ln(lambda) of the expected counts is above 500.
   - Reviewer's independent numbers: own fit 0.2064, maximum likelihood 0.214 (a_10 = 0.119 and 0.123). 1000 simulated samples of 100,000 events for the printed sky give a mean -2 ln(lambda) of 155, smallest 84, none accepted; the paper has 25 to 35 and 8 accepted. With the quadrupole divided by 2.4: mean 31, 12 accepted, a_10 0.054. The reviewer concludes that the paper's example is inconsistent with itself.
   - Repeated here with other code and seed 20261225: mean 157, smallest 86.5, none accepted, a_10 0.123; divided by 2.4: mean 32.1, 7 accepted, a_10 0.053.
   - The page quotes no size. The test compares the tool with the independent fit.
2. **`lmax-sensitivity` silent at the right L. Not met, replaced.**
   - The check takes the smaller p of the refits at L - 1 and L + 1. At L = 2 the refit at L = 1 is wrong on purpose and moves the dipole, so the warning fires although L = 2 is right. The refit at L = 3 does not move it.
   - Reviewer's independent result: L - 1 must move the dipole when a quadrupole is really there, so silence at the right L cannot be expected; p = 1.3e-27 at L = 1 and 1.0 at L = 3. The run here gave the same (1e-27 and 1).
   - The page says which refit means what. With 1000 events and L = 1 the false dipole of 0.206 gives p = 0.70 and no warning, hence "silence is no proof".

## Tests

`test_anisotropy_and_acceptance_sources.py`, 9 tests. Each fails on at least one of 25 broken variants, none committed, and every variant is detected:

- `cosmic-ray-measurements.md`: growth for any non-uniform exposure (the wording of Part B); linear growth; no leakage; another condition of the tool; the meanings of L + 1 and L - 1 exchanged; silence as proof; the mark at Linsley removed; Sommers 2001 back in the citation of the joint fit; "before looking" deleted; L taken from the data; the wrong exposure removed as a cause.
- `correction-chain.md`: factor pi^2; plus sign before the root; 2 instead of 4 in the root; L missing in the root; wrong limit at L = 0; condition on the flux removed; "confirmed" instead of `to-verify`.
- Record: Linsley at `full-text`; an unknown read level; claim C01 with linear growth.
- Test code: an exposure without a hole; another quadrupole; no cosine law in the Monte Carlo; a right exposure where a wrong one is expected.

## For Part B

- Proposal 2 says that "with non-uniform exposure or unseen regions of sky" the variance blows up. The paper limits this to unseen regions. The page follows the paper.
- Proposal 3 calls `lmax-sensitivity` "the check that L was fixed well". It can show that L is too low. It fires at a right L as well, and it cannot confirm one.
- Proposal 2 presents fixing L before looking as the conclusion of the abstract. The abstract says only that the variance grows exponentially with the assumed bound L if the coverage is zero somewhere. The page now gives the rule as its own and cites the paper for the reason.

## Checks before the review, at `7803b81ef`

Exit code 0 each: `check_layering.py`, `check_naming.py`, `check_wiring.py --since 6c096bff6`, `reference_inventory.py --check`, `skill_scripts.py --check`, `check_packaging.py`, `check_routing_static.py`, `measure_entrypoints.py`, `lint_task.py`; the modules `test_method_references`, `test_reference_links` (three), `test_routing_tables`, `test_one_owner_per_topic_x2`, `test_doc_consistency`, `test_skill_scripts`, `test_subprocess_timeouts`, `test_reference_overlap_error`, `test_sky_anisotropy`, all of `tests/skills/hep_citations`, the anisotropy, acceptance, weight and rare-signal modules of hep-measurement, and the new module. Snapshot: identical (`<work root>/wp-f/snapshots/head.json`).

Bytes: `cosmic-ray-measurements.md` 24,294 to 24,508 (+214 of 220; 68 below the soft limit); `correction-chain.md` 22,944 to 23,107 (+163); `SKILL.md` and the guide unchanged.

## Fix round after the review

Findings and dispositions: `review-dispositions/wp-f.md`.

- **A wrong exposure moves the dipole at L + 1 too.** Isotropic sky, L = 1, true exposure 1 + 0.1 sin^2(delta) times the map: false dipole 0.076; p of the refit at L = 2 is 0.64 with 10,000 events, 8e-4 with 100,000 and 4e-36 with 1,000,000. The page names both causes.
- **Read level.** The places of Sommers and of Billoir and Deligny are complete now: both papers were read whole. While this was checked, the entry of Ahlers and Mertsch turned out too wide. Sec. 5 and Appendix A were read only at their start, and Sec. 2 before 2.1, most of Sec. 3.1 and Sec. 4 not at all. The entry is corrected. No statement of a page rests on the unread parts.

## Checks after the merge of the integration branch, at `caf5fe090`

Merged: `task/hep-measurement` at `a83b4532f` (contains WP-G). Conflicts in the CHANGELOG and the follow-ups: both entries kept. The inventories and `tools/skill_scripts.json` are regenerated; the README of hep-measurement counts 45 test modules.

The checks of the section "Checks before the review" and the WP-G test module `test_dis_measurements`: exit code 0 each. All 25 broken variants are detected. Snapshot: identical, 160 files.

Bytes: `cosmic-ray-measurements.md` 24,514 (+220 of 220); `correction-chain.md` 23,107 (+163); `SKILL.md` and the guide have no change from this package.

Open at that point: the full suites (C1, C2) and the two criteria not met.

## Card registered again, 2026-12-24

SHA-256 `d2fda2b8572c421843cd993e470e76ef19ad9a65de4521e82a3a38d182b3505c`. Two criteria replaced with the author's approval; everything else is unchanged.

| Registered first | Observed | Replacement | Observed |
| --- | --- | --- | --- |
| false dipole at L = 1 between 0.04 and 0.06 | 0.206, not met | agrees with an independent weighted fit to 1% | met |
| smallest p of `lmax-sensitivity` above 0.01 at L = 2 | 1e-27 from the refit at L = 1, not met | the refit at L + 1 has p above 0.01 at L = 2 | p = 1, met |

Reason: the first criterion used a number of the paper that does not fit the sky printed there; the second asked for something that the check cannot do. The replacements are not blind.

## Full runs

- `e10947f11` (jobs 8944637 to 8944639, 5.43 core-hours): 16,531 tests, 1 failed: `test_g4sim_digi_assess`, `test_recommends_g4sim_digi_and_apply_writes_a_plan_digi_jobs_passes`. It asserts that a measured time saving is above 0 (observed -0.09 core-minutes). This package does not touch that code. The test passed three of three times alone.
- `a2edc881e` (jobs 8944910 to 8944912, 5.17 core-hours): 16,531 tests, 0 failed. The timing test passed, and three of three times alone: a flake under gate C2.
- Final head `f3a1bc7f0` (jobs 8945072 to 8945074): 0 failed; 31 static checks pass, 2 host checks skipped.
- **Merge.** `118fcc295`, the same tree as the tested package head.

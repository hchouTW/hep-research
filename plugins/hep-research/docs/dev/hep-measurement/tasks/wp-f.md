# WP-F: Full-text checks of the five papers of item 6

## Background

`cosmic-ray-measurements.md` cites four papers on anisotropy methods, and `correction-chain.md` cites one on the acceptance of a particle telescope. Only their bibliographic data were checked. The page tells the user to fix the maximum multipole order before looking, but not why.

## Objective

Each of the five papers has a source record that says at which level it was read, and each statement that the plugin draws from it is compared with the text. The page gives the reason of Billoir and Deligny for fixing the maximum order, and the acceptance formula of two coaxial discs has a derivation and a test that do not depend on the paper.

## Scope

### In Scope

- [ ] Full-text checks of Linsley 1975, Sommers 2001, Billoir and Deligny 2008, Ahlers and Mertsch 2017, Sullivan 1971 (Part B, item 6, proposal 1)
- [ ] The reason for fixing the maximum order, with a pointer to `lmax-sensitivity` (Part B, item 6, proposal 2)
- [ ] The formula of two coaxial discs: confirmed from the paper, or left `to-verify` with the reason (Part B, item 6, proposal 4)
- [ ] Corrections of hep-measurement pages where a source contradicts them; follow-ups for pages of other skills

### Out of Scope

- Any change to files of hep-statistics, hep-detector or hep-citations, to contracts, versions or evals.
- The other sources of the anisotropy section (Alexandreas, Bonino, Compton and Getting, Farley and Storey).
- New tools: the joint fit and the full-sky dipole exist in `sky_anisotropy.py` (Part B, item 6, proposal 3).

## Repository Context

- `skills/hep-measurement/references/cosmic-ray-measurements.md`: 24,294 bytes at the branch point `6c096bff6`; soft limit 24,576.
- `skills/hep-measurement/references/correction-chain.md`: 22,944 bytes; section "Acceptance from generation records".
- `skills/hep-measurement/scripts/acceptance_from_generation.py`: function `sullivan_two_disc`; `tests/skills/hep_measurement/test_acceptance_from_generation.py` compares it with a Monte Carlo for one geometry. No test reads the formula from the page.
- `skills/hep-statistics/scripts/sky_anisotropy.py`: the joint fit and the check `lmax-sensitivity`; read only.
- `skills/hep-citations/scripts/manage_literature.py`: writes the `literature-record`.

## Technical Approach

1. Only open copies are used: arXiv, publisher open access, institute pages, NASA. A closed paper is not fetched through an institute subscription, because the assignment allows open copies only. A paper that is not open is recorded at the level `abstract+metadata`.
2. The source records are a `literature-record` in the records folder, made with `manage_literature.py` (hep-citations, "Literature record"). It holds the read level, the places read and the reason for each unread paper. No paper is committed.
3. The formula of two coaxial discs is derived by integration and checked by three routes that do not use it: a Monte Carlo of straight tracks, an integral over the overlap of the two discs, and a published number of another author.
4. The statement on the error growth is checked with the coupling matrix of `sky_anisotropy.py` on the exposure that the paper uses.
5. OQ-1 applies (one fix round). D1 to D3 are not touched. Environment: Python 3.13.18, NumPy 2.4.6, SciPy 1.17.1, login node.

## Deliverables

- `docs/dev/hep-measurement/citations/item-6-input.json` and `docs/dev/hep-measurement/citations/item-6.literature-record.json` (to be created)
- `skills/hep-measurement/references/cosmic-ray-measurements.md`, `skills/hep-measurement/references/correction-chain.md` (changed)
- `tests/skills/hep_measurement/test_anisotropy_and_acceptance_sources.py` (to be created)
- `docs/dev/hep-measurement/follow-ups.md`, `CHANGELOG.md` (entries)
- Regenerated: `docs/reference-inventory.json`, `docs/reference-inventory.md`, `tools/skill_scripts.json`

## Acceptance Criteria

- Each of the five papers has a source record with its read level, date and places, or with the reason why it was not read. The record passes `contracts/validate.py --strict`.
- A statement of the plugin that a source contradicts is corrected on hep-measurement pages. A statement that rests on an unread paper is marked `to-verify`.
- `cosmic-ray-measurements.md`: at most 220 bytes added, all changes of this package together. `SKILL.md` and the guide: 0 bytes.
- Error growth with a hole in the exposure (latitude -35 deg, zenith angle up to 60 deg, nside 16): the standard deviation of a_10 per event grows by a factor above 2 at each step from L = 1 to L = 6 (paper, Sec. 5.1).
- The same exposure plus 0.1 times its mirror image, so without a hole: the standard deviation at L = 8 is less than 1.05 times that at L = 3 (paper, Sec. 5.3 and Fig. 6).
- Leakage: for the intensity 1 + 0.1 sin^2(theta) - 0.2 cos^2(theta) on the exposure with the hole, the fit with L = 1 gives the dipole amplitude of an independent weighted fit to a relative 1% (replaces the band 0.04 to 0.06, see the log), and the fit with L = 2 gives less than 1e-9.
- `lmax-sensitivity` on the expected counts of that sky with 100,000 events: at L = 1 the refit at L + 1 has p below 0.01; at L = 2 the refit at L + 1 has p above 0.01 (replaces "smallest p above 0.01 at L = 2", see the log).
- Two discs, formula read from the page: equal to the overlap integral within 1e-6 (relative) at four geometries; within 4 standard errors of a Monte Carlo at three geometries (200,000 tracks each, seed 20261224); 0.4367 cm^2 sr within 5e-5 for radii 0.95 cm and separation 4.08 cm, the value printed in a Caltech report of 1981.
- Each new test fails on a broken variant, listed in the execution log.

## Validation

- `python3 -m unittest tests.skills.hep_measurement.test_anisotropy_and_acceptance_sources`, then the common gates C1 to C13 of the task file.

## Open Questions

- Looked at before this card: the error growth, the published value 0.4367 and the limits of the script against the older formula were computed once while the papers were read. The criteria on them therefore confirm; they are not blind. The bands for the growth and the leakage are those of the paper. The leakage, the `lmax-sensitivity` check, the overlap integral and the new Monte Carlo were not run before the card.
- Risk: Linsley 1975 and Sullivan 1971 have no open copy in the indexes searched. Their formulas then stay `to-verify` as attributions.
- Stop: a statement that a gate needs rests only on an unread paper.

## References

- `docs/dev/hep-measurement/hep-measurement-task.md`: Part A (A8, WP-F), Part B (item 6; "Constraints from existing rules")
- P. Billoir, O. Deligny, arXiv:0710.2290v2; P. Sommers, arXiv:astro-ph/0004016v1; M. Ahlers, P. Mertsch, arXiv:1612.01873v1
- J. Linsley, doi:10.1103/PhysRevLett.34.1530; J. D. Sullivan, doi:10.1016/0029-554X(71)90033-4 (abstracts only)
- N. Gehrels, D. L. Chenette, Caltech Space Radiation Laboratory, Internal Report 84 (1981)

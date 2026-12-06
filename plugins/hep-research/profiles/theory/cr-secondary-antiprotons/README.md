# Secondary antiproton source term profile

Profile `theory:cr-secondary-antiprotons`, version 0.2.0: the source term of secondary antiprotons,

    q_ij(T) = 4 pi n_j int_{T_th}^oo dT_i phi_i(T_i) dsigma_ij/dT(T_i, T),

for cosmic-ray projectiles i = p, He on interstellar targets j = H, He (channels pp, pHe, Hep, HeHe), times the
antineutron and hyperon factor (2 + Delta_IS + 2 Delta_Lambda). The conventions are those of the hep-theory
reference `skills/hep-theory/references/cosmic-ray-propagation.md` (section "Secondary antiprotons: source-term
conventions", after Korsmeier, Donato and Di Mauro 2018, di Mauro et al. 2014 and Winkler 2017). It needs no
experiment profile and holds no detector, data or blinding content.

The cross sections are a **TOY** x-scaling form, (sigma0 / T_i) (1 - T/T_i)^n above the pp threshold, with constant
channel factors and constant Delta_IS and Lambda-bar/pbar, all **ILLUSTRATIVE**: none of the published
parametrizations is used for the prediction. The toy form is chosen because the source integral for a power-law
primary then has a closed form, an incomplete beta function, which benchmarks the profile's numerical integration.

**External benchmark (open question B2, 2026-10-15).** Table VI of di Mauro, Donato, Goudelis and Serpico, PRD 90
(2014) 085017 (arXiv:1408.0288v3) prints the pp-induced source term at T = 5, 10, 100, 500 and 1000 GeV.
`scripts/published_benchmark.py` recomputes it from the same paper's closed-form parametrizations (Eqs. (11)-(13)
with Tables III-V; inelastic cross section Eqs. (B1)-(B2), Table VII; `models/xs-dimauro2014-pp.json`), n_H = 1 cm^-3
and the proton flux of arXiv:1402.0321v2 Sec. 2.3 that the paper names. Tolerance per entry: the paper's own Table VI
error. 12 of 15 entries are reproduced (within 2.5% at 5 and 10 GeV, within 6.5% up to 500 GeV); Eq. (11) at
1000 GeV (+9.3% against 6.9%) and Eq. (13) at 500 and 1000 GeV (dependent on the unstated upper limit of the
projectile-energy integral) are documented, not reproduced, as are the spline, Tan & Ng and Duperray et al. columns
(no closed form in the paper, or an ambiguous parameter set). The proton-flux parameters are printed in running text,
not a table (claim `crpb:C09`). Benchmark file: `benchmarks/published-source-term-dimauro2014.json`.

`model.family` is `cosmic-ray-secondary-source-term`, not `cosmic-ray-propagation`: the validator's
`theory.degeneracy_missing` rule does not apply, and the theory-spec lists no degenerate directions. A source term is
not a propagation prediction and cannot drive a propagation-parameter fit.

This README is for people. The skills route through [index.md](index.md); the manifest is
[profile.json](profile.json).

**Published sets (cr-flux-fits P1, 2026-11-23).** `scripts/published_sets.py` adds two published sets covering pp, pHe,
Hep and HeHe with antineutrons and hyperons: Winkler 2017 (`models/xs-winkler2017.json`, the ancillary tables of
arXiv:1701.04866, read in place from a local copy with its sha256 checked, not shipped; the set of Setup 1 of Heisig
et al. 2020) and Korsmeier, Donato and Di Mauro 2018 Param. II-B (`models/xs-korsmeier2018-IIB.json`, closed form).
Each lists its parameter uncertainties as nuisances (`published_sets.py nuisances`) and is the nominal set of one
source-term prediction (`predictions/source-term-winkler2017.prediction.json`,
`predictions/source-term-korsmeier2018-iib.prediction.json`, the other set as a model alternative). External
benchmarks, tolerances committed first: the Winkler 2017 printed pp formulas against its own table pass (94% of
points within 5%, misses only at sqrt(s) <= 8.3 GeV); Korsmeier 2018 II-B against USINE's independent tabulation
fails (1.4%), so that set does not count as benchmarked; its R factor as printed gives a source term about twice
Winkler's at 5-20 GeV (claim crpb:C15). A second entry (2026-11-26,
`benchmarks/published-xs-korsmeier2018-IIB-authors.json`) compares the closed form with the authors' own Supplemental
Material table (crpb:S09; `published_sets.py benchmark --set korsmeier2018-IIB --authors-table FILE`, local copy, not
shipped): it also fails (1 of 563 points within 5%); above sqrt(s) = 10 GeV the table is 1.8-2.9 times the closed
form, which agrees with USINE's tabulation there. The cause is the profile's column reading, not a convention of the
table: that entry's indices selected the (Z,A) = (1,2) and (6,12) columns (factors 2^D1 and 3^D1), as the authors'
code CRXS shows (crpb:S10, claim crpb:C19). A third entry (2026-11-27,
`benchmarks/published-xs-korsmeier2018-IIB-authors-header-columns.json`, the default of `--authors-table`) selects
columns by their header labels: 502 of 562 points pass, every point above sqrt(s) = 10 GeV within 0.15%, but 25
misses below 10 GeV lie just outside the committed R-reading envelope (by at most 0.10%, on its linear edge; the
authors' code uses the linear exponent, claim crpb:C20), so under the committed rule the set still does not count.
Since 2026-11-27 (dispatch 5, maintainer decision) the model takes the authors' linear R exponent
(`pp.R_exponent = 1`, from CRXS cpp/src/xs_definitions.cxx line 51 with C0 = 1, claim crpb:C20; not fitted); the
three earlier entries evaluate the printed exponent explicitly, so their records reproduce. This lowers the K18
prediction below sqrt(s) = 10 GeV only: by factors 0.49-0.83 in the bins from 1 to 20 GeV, below 0.1% above 20 GeV,
and K18/W17 becomes 0.94-1.08 in every bin. A fourth entry
(`benchmarks/published-xs-korsmeier2018-IIB-authors-linear-R.json`, `--authors-entry
korsmeier2018-IIB-authors-linear-R`; reference, columns, points, tolerance and attribution rule copied unchanged and
committed first) runs the model as it ships: 562 of 562 points within 5%, largest |dev| 0.26%. It is not blind (the
0.26% was seen in a dispatch-4 diagnostic before the entry existed); whether it counts as P1-1's second benchmarked set
is for the physics reviewer.

## What it holds

- **Models** (`models/source-term-models.md`) and two toy cross-section sets (`models/xs-toy-*.json`), used as
  model alternatives.
- **Derivation** (`scripts/derive.py`, recorded in `derivations/`): SymPy checks of the closed form above and below
  threshold, of broken power laws by pieces, and of the antineutron/hyperon bookkeeping; `derivations/theory-spec.json`
  is the theory-spec artifact.
- **Prediction** (`scripts/predict.py`): q per channel and in total, channel fractions, switches for antineutrons and
  hyperons, bin averages; `predictions/source-term-benchmark.prediction.json` is the prediction artifact with two
  model-alternative objects (toy set B; antineutrons without isospin enhancement), written by
  `scripts/make_artifacts.py`.
- **Benchmark** (`predict.py --benchmark`, settings in `benchmarks/source-term-benchmark.json`): numerical quadrature
  against the closed form for every channel, for power-law and broken power-law primaries, on both sides of the
  threshold, plus a hand-computed point.
- **External benchmark** (`scripts/published_benchmark.py`, `benchmarks/published-source-term-dimauro2014.json`):
  the published pp source term (above).
- **References** (`evidence/`, namespace `crpb`): di Mauro et al. 2014 read in full (2026-10-15); the proton-flux
  paragraph of arXiv:1402.0321v2 read; Korsmeier et al. 2018 and Winkler 2017 opened for their tables and ancillary
  files only (no tabulated source term, claim `crpb:C11`).

## Using it

```bash
python3 scripts/derive.py
python3 scripts/predict.py                         # benchmark point, numerical integration
python3 scripts/predict.py --method closed-form
python3 scripts/predict.py --xs models/xs-toy-B.json
python3 scripts/predict.py --benchmark
python3 scripts/published_benchmark.py          # external benchmark, di Mauro et al. 2014 Table VI
python3 scripts/make_artifacts.py --check
```

## Tests

```bash
python3 -m unittest discover -s tests -t tests
```

`test_derivation.py` (SymPy), `test_missing_dependency.py`, `test_benchmark.py`, `test_published_benchmark.py`,
`test_prediction.py`,
`test_artifacts.py` (both artifacts validate; the theory-spec validates without `degenerate_directions`, while the same
spec relabelled as a propagation family fails) and `test_convention_mismatch.py`. Needs numpy, scipy and sympy.

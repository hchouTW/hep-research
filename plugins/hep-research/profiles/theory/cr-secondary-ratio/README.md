# Cosmic-ray secondary ratio profile

Profile `theory:cr-secondary-ratio`, version 0.1.3: the first narrow cosmic-ray propagation domain. It predicts the
stable secondary-to-primary ratio B/C (boron from carbon and oxygen) in a weighted-slab (leaky-box) model and in a
1D diffusion-halo model with a thin disc (pure diffusion, and closed forms with convection and decay), derives that the two agree for an escape grammage
lambda_esc = n_H m_H h v L / D, and records the consequence: B/C constrains D0/L, not D0 and L separately. It needs
no experiment profile and holds no detector, data or blinding content.

All shipped cross sections and transport values are **ILLUSTRATIVE** placeholders: the code and its checks are the
deliverable, not the numbers. Excluded: reacceleration, energy losses, energy-dependent or
published cross sections, solar modulation, 2D geometry, comparison with data, and any propagation code.

This README is for people. The skills route through [index.md](index.md); the manifest is
[profile.json](profile.json).

## What it holds

- **Models** (`models/secondary-ratio-models.md`) and two illustrative cross-section sets (`models/xs-*.json`).
- **Derivation** (`scripts/derive.py`, recorded in `derivations/`): SymPy checks of the slab and thin-disc closed
  forms, their equivalence, the D0/L invariance and the finite-disc solution; `derivations/theory-spec.json` is the
  theory-spec artifact (`model.family: cosmic-ray-propagation`, `degenerate_directions: ["D0/L"]`).
- **Prediction** (`scripts/predict.py`): B/C at any parameter point, on grids, or bin-averaged in ln(E/n);
  `predictions/bc-benchmark.prediction.json` is the prediction artifact at the benchmark point, written by
  `scripts/make_artifacts.py`.
- **Provider** (`scripts/provider.py`, protocol `cr-provider/1`, declared in `profile.json` under `provider`): the
  closed-form B/C of the 1D thin disc for fits through `core/provider`. Its values are the ratio of the
  bin-integrated fluxes of B and C (`bin_semantics: bin-integrated`), weighted by the model's carbon flux for a source
  dQ/dE_k/n proportional to R^-2.3 (convention `crsr:primary_spectrum`; derivation step 5 of
  `derivations/derivation-record.md`), not the uniform ln(E/n) average of `predict.bin_averaged`
  (`crsr:bin_average`). Limits: carbon is the only primary propagated with the model's source; O enters at its fixed
  observed ratio to C, and C is a pure primary. The values are for bins in kinetic energy per nucleon only (axis
  `ekn`; requests on another axis are refused): a rigidity-binned B/C (as magnetic spectrometers publish it) needs
  per-isotope fluxes on the rigidity axis and, at the benchmark point, is about 15-20 % above the provider's value at
  E/n edges mapped from rigidity. Solar modulation needs the unbinned per-isotope fluxes and cannot be applied to these values. The
  stated numerical tolerance 1e-6 (8 against 32 quadrature nodes) holds for bins up to about one decade in E/n.
  The weight is exact only because this transport has no energy-changing term: a closed-form provider that adds
  reacceleration, energy losses or convection must recompute it from the extended transport.
- **Benchmark** (`predict.py --benchmark`, settings in `benchmarks/bc-benchmark.json`): the closed forms against the
  profile's own numerical solutions (slab ODEs averaged over the path-length distribution; finite-thickness disc
  solved exactly and by finite volumes, and its thin-disc limit).
- **References** (`evidence/`, namespace `crsr`), cited from background knowledge; four of them opened on 2026-10-15
  for their tables and captions only, in the search for an external benchmark.
- **Convection and decay** (`scripts/convection_decay.py`, derivation `scripts/derive_convection_decay.py`,
  recorded in `derivations/convection-decay-record.md`): closed forms of the thin-disc model with a constant wind
  V_c and radioactive secondaries (10Be at rate 1/(gamma tau_0), half-lives from NUBASE2020 via `core.constants`,
  10Be -> 10B gain; fully stripped 7Be stable), their pure-diffusion limits, dimension checks, and a benchmark
  against `scipy.integrate.solve_bvp` (`--benchmark`, settings `benchmarks/convection-decay-benchmark.json`,
  ILLUSTRATIVE set `models/xs-illustrative-decay.json`).
- **External benchmark: open (B1).** No publication examined on 2026-10-15 prints B/C or the escape grammage in a
  table for inputs this profile can reproduce (they tabulate fit parameters or cross sections and show B/C in
  figures only). The search, the reason per paper and what would close it are recorded in
  `benchmarks/external-benchmark-search.json` (claim `crsr:C06`); no value is read off a figure.

## Using it

```bash
python3 scripts/derive.py
python3 scripts/predict.py                                  # benchmark parameter point
python3 scripts/predict.py --set D0_cm2_s=2e28 --set L_kpc=6
python3 scripts/predict.py --grid D0_cm2_s=1e28,2e28,4e28 --grid L_kpc=2,4,8 --out grid.json
python3 scripts/predict.py --benchmark
python3 scripts/make_artifacts.py --check
python3 scripts/derive_convection_decay.py
python3 scripts/convection_decay.py --set V_c_kms=20
python3 scripts/convection_decay.py --benchmark
```

For a grid fit, call `predict.evaluate(cfg, overrides)` or `predict.bin_averaged(cfg, edges, overrides)` per grid
point (`cfg` from `benchmarks/bc-benchmark.json`); `predict.grid` returns the Cartesian product, row-major.
For a fit through the provider protocol, run `python3 scripts/provider.py --request REQUEST.json --response
RESPONSE.json` (or `--serve`).

## Tests

```bash
python3 -m unittest discover -s tests -t tests
# or, from the plugin root: python3 -m unittest discover -s profiles/theory/cr-secondary-ratio/tests -t .
```

`test_derivation.py` (SymPy), `test_missing_dependency.py`, `test_benchmark.py`, `test_prediction.py`,
`test_convection_decay.py` (B2: limits, units, solve_bvp, conservation), `test_artifacts.py` (both artifacts validate; a theory-spec without `degenerate_directions` fails with
`theory.degeneracy_missing`) and `test_convention_mismatch.py`. Needs numpy, scipy and sympy.

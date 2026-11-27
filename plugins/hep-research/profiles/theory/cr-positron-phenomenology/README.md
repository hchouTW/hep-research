# Positron phenomenology profile

Profile `theory:cr-positron-phenomenology`, version 0.1.0. The diffuse-plus-source parametrization of the cosmic-ray
positron flux at the top of the atmosphere published with the time-integrated positron flux of 2019 [eplus:C01]: a
power-law diffuse term and a power-law source term with an exponential cutoff, both in the shifted energy
Ehat = E + shift. It is a description of the spectrum, not a propagation model: it holds no energy losses, sources or
modulation model, and its shift is never a modulation parameter.

This README is for people. The skills route through [index.md](index.md); the manifest is
[profile.json](profile.json).

## What it holds

- **Model** (`models/positron-diffuse-source.md`): the formula, parameters and units, the 1/E_s >= 0 fit coordinate,
  validity and limits, and how a fit uses it.
- **Closed form** (`scripts/positron_model.py`): point values, bin averages (Gauss-Legendre in ln E), and the plugin
  function `predict(theta, edges)` for `skills/hep-statistics/scripts/covariance_fit.py fit --allow-plugin`.
- **Artifacts** (`scripts/make_artifacts.py`): the theory-spec and the start-point prediction on the 74 published
  bins (`benchmarks/start-point-bins.json`).
- **References** (`evidence/`, namespace `eplus`), restated from the experiment profile's public ledger.

## Using it

```bash
python3 scripts/positron_model.py --point 10 100 --theta 0.0651 -4.07 6.8e-5 -2.58 1.10 1.23e-3
python3 scripts/make_artifacts.py --check
```

## Tests

```bash
python3 -m unittest discover -s tests -t tests
```

`test_model.py` (quadrature against adaptive integration, limits, units) and `test_artifacts.py` (both artifacts
validate and are current; the prediction passes the comparison gate with one declared level identification). NumPy and
SciPy.

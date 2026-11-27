# Positron phenomenology profile: routing map

Profile `theory:cr-positron-phenomenology`: the diffuse-plus-source parametrization of the cosmic-ray positron flux
at the top of the atmosphere [eplus:C01], as a closed-form model for fits on bin integrals. Paths are relative to this
folder. It needs no experiment profile; data come as dataset records from the experiment profile that owns them.

| Request | Read |
|---|---|
| The parametrization, parameters, units, validity, the 1/E_s = 0 boundary, the energy shift | `models/positron-diffuse-source.md` |
| Point values and bin averages; the plugin for `covariance_fit.py fit --allow-plugin` | `scripts/positron_model.py --help` |
| Theory-spec and the start-point prediction (comparison gate input) | `derivations/theory-spec.json`, `predictions/start-point.prediction.json` (regenerate with `scripts/make_artifacts.py`) |
| Checks run and not run | `derivations/derivation-record.md` |
| References and what is attributed to them | `evidence/sources.json`, `evidence/claims.json` |

Conventions: `conventions.json`. The energy shift `ehat_shift_gev` belongs to the parametrization: never pass it to
core/provider or `propagation_fit.py` as a modulation parameter, and never modulate this model again (P17 of the
cr-flux-fits plan). Fits, intervals and the boundary toy calibration of the cutoff test belong to hep-statistics
(`skills/hep-statistics/scripts/covariance_fit.py`).

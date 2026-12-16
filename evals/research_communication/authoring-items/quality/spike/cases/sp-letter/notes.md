# Analysis notes for a Letter (synthetic; no real experiment or data)

Search for a narrow scalar resonance X decaying to two photons, pp collisions at sqrt(s) = 13.6 TeV,
integrated luminosity 140 fb^-1 (uncertainty 1.7 %).

Selection: two isolated photons, E_T > 40 GeV and 30 GeV, |eta| < 2.37 excluding 1.37 < |eta| < 1.52.
Mass range searched: 200 GeV < m_X < 2500 GeV. Background: analytic fit of the diphoton mass spectrum
(function choice validated with spurious-signal tests; spurious signal below 20 % of the statistical uncertainty).

Results (artifact ids in brackets):
- [res-01] Largest excess at m = 750 GeV: local significance 2.1 sigma, global significance 0.6 sigma (look-elsewhere
  effect over the full mass range, estimated with pseudo-experiments).
- [res-02] Upper limits at 95 % CL (CLs, asymptotic formulae checked with toys at three mass points) on
  sigma(pp -> X) x B(X -> gamma gamma): from 3.1 fb at 200 GeV to 0.12 fb at 2500 GeV; expected limits within
  the 2-sigma band everywhere.
- [res-03] Limits are for the narrow-width approximation (Gamma_X / m_X < 1 %) and a spin-0 signal produced by
  gluon fusion; for a spin-2 hypothesis the acceptance differs by up to 12 % and limits were not recomputed.
- [res-04] Dominant systematic uncertainties on signal yield: photon identification 2.4 %, luminosity 1.7 %,
  photon energy scale (affects peak position, 0.5 % of m_X), trigger 0.9 %.

Floats available: fig-mass (diphoton mass spectrum with fit, ratio panel), fig-limit (observed and expected limits
with bands), tab-syst (systematic uncertainties).

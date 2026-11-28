# Time-series modulation fit: synthetic closure (SYNTHETIC)

Closure study of `skills/hep-statistics/scripts/modulation_series_fit.py` (cr-flux-fits plan r15, card T1): per-period
force-field potentials on one shared spline LIS, fitted over the 149 Bartels rotations of the AMS-02 proton and helium
per-rotation records (each species masked on the rotations its record lacks), with the H2 covariance at each of four
cross-period correlation times and the time-independent systematics as explicit nuisances. Everything here is
SYNTHETIC: the LIS, the potentials and the toy data are generated; only the bins, the uncertainty columns and the
rotation lists come from the records.

```bash
python3 examples/modulation-series-fit/closure.py configs --out DIR       # the four toy-set configurations
python3 examples/modulation-series-fit/closure.py chunk --start 0 --stop 25 --seed 1 --out c0000.json
python3 examples/modulation-series-fit/closure.py summarize --inputs c*.json --out summary.json
```

A chunk is a toy batch: run it as a batch job, never on a login node. The design (truth, period grid, LIS convention,
tau alternatives, nuisances, toy count, start point, the T1-1 rules and the failed-toy rule) was committed in
`VALIDATION.md` (CRFLUX-T1) before any toy ran; `tests/examples/test_modulation_series_fit.py` checks it on a few
periods.

## Charge sign and polarity reversal (card T2)

`t2_campaigns.py` drives the T2 campaigns of the same tool. The C90 closure is SYNTHETIC (a logistic truth on the bins,
rotations and errors of the AMS-02 positron-to-electron ratio table). The family comparison fits OBSERVED proton and
antiproton per-rotation records with the three polarity families; its calibration toys would be SYNTHETIC, generated at
each family's fit to those data. In the cr-flux-fits run the observed fits failed goodness of fit and were not
toy-calibrated (escalation 46). The `supplement-*` commands run a SUPPLEMENTARY synthetic stand-in calibration instead:
data generated from the reference family on the same grid, fitted and toy-calibrated the same way, never the verdict.
Both calibrate commands need the toy pilot's output (`--pilot`): a set with more failed toys than the committed rule
allows is not calibrated (`calibrated: false`, null p-values).

```bash
python3 examples/modulation-series-fit/t2_campaigns.py c90-predict --out pred.json         # Fisher, no toy
python3 examples/modulation-series-fit/t2_campaigns.py c90-chunk --start 0 --stop 25 --out c0000.json
python3 examples/modulation-series-fit/t2_campaigns.py c90-summarize --inputs c*.json --pilot pilot.json --out s.json
python3 examples/modulation-series-fit/t2_campaigns.py families-chunk --start 0 --stop 1 --out observed.json
python3 examples/modulation-series-fit/t2_campaigns.py family-toys-chunk --observed observed.json --start 0 --stop 10
python3 examples/modulation-series-fit/t2_campaigns.py families-calibrate --observed observed.json --inputs t*.json --pilot p.json
```

Chunks and the data fit are batch jobs, never login-node runs. The epoch edges, switch date, truth, toy counts, seeds
and the T2-2 and T2-4 rules were committed in `VALIDATION.md` (CRFLUX-T2) before any of them ran.

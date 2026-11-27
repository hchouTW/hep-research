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

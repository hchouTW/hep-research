# simcal performance record (task g4sim-digi)

Development record, not shipped. It holds the benchmark runs of `tools/bench/simcal_speed.py` and the adversarial runs behind
WP4's version list `PPF_FAST_PAIRS` (`core/simcal/toy.py`), with the Slurm job, node and CPU of each run. Figures from
different CPU models are never compared: each before/after comparison runs the benchmark commit and the commit under test
in the same job.

## Environment

- Partition nodes mix CPU models and offer no feature that selects one (login host Intel Cascadelake; the jobs below ran on
  AMD EPYC 9654 nodes). The baseline run and the base half of each before/after job had one CPU (affinity 1). The commit-under-test half of job
  8207252 had five (affinity 5, for fast-4); its other variants are single-threaded (BLAS and OpenMP threads 1), but the
  card's one-CPU design was not kept for that half (found by the final review).
- Python 3.13.2, NumPy 2.2.2, SciPy 1.16.1 (the site's conda env, the golden-case capture environment), x86_64; second
  interpreter for the adversarial test: Python 3.13.18, NumPy 2.4.6, SciPy 1.17.1 (the CI pin).

## Baseline (rule 2): job 8206273

hpa-wn10, AMD EPYC 9654, commit 16599628c (the benchmark script's own commit, which measures the base code), 3 repetitions,
full sizes (digitize 2,000 events, evaluation 10,000 events, toy B = 500 with 5,000 MC events).

| Case | Path | Figure |
|---|---|---|
| digitize-2k-off | Python | 0.677 ms/event (median) |
| digitize-2k-on | Python | 0.706 ms/event (median) |
| eval-g4sim-10k | Python | 8.96 s warm median (first 9.31 s) |
| eval-quantile-10k | Python | 13.78 s warm median (first 13.86 s) |
| toy-reference-500 | scipy | 5.61 s (median) |
| toy-reference-1000 | scipy | 11.07 s (median) |
| toy-reference-2000 | scipy | 22.17 s (median) |

`g4sim_digi` and the toy fast path were not available at the base (no `HEP_G4SIM_DIGI_BIN`; no guarded fast path).

## WP4 adversarial runs (the version list)

`tests/core/test_simcal_toy_ppf.py` adversarial test, full tier, with the fast path forced by the test hook (the pair not yet
listed, `listed: false`); the job ran at commit f39206124, the login run on the WP4 code before it was merged (its record names no commit):

| Run | Interpreter | Poisson points (identical) | Binomial points (identical) | Wrong-candidate points accepted | Status |
|---|---|---|---|---|---|
| login host (Cascadelake), 2026-12-05 (supporting) | SciPy 1.16.1 | 4,442,273 (all) | 4,608,004 (all) | 0 of 8,884,546 / 9,216,008 | passed |
| job 8206412, hpa-wn23, AMD EPYC 9654 | SciPy 1.16.1 | 4,442,273 (all) | 4,608,004 (all) | 0 of 8,884,546 / 9,216,008 | passed |
| job 8206412, hpa-wn23, AMD EPYC 9654 | SciPy 1.17.1 | 4,442,273 (all) | 4,608,004 (all) | 0 of 8,884,546 / 9,216,008 | passed |

Every point gave scipy's ppf bit for bit, with and without a wrong candidate injected (shift +1 and -1, never accepted). No point
of the test's in-band grid (case `ulp`, inside the guard's band) was accepted from a candidate (Poisson 4,302,139 and binomial 4,427,659 band points, all
recomputed by scipy), while points just outside the band were (Poisson 1,876 of 3,896, binomial 1,987 of 4,037: the positive
control that the guard is not simply always on). Figures are the same on the three runs. On these runs
(`'1.16.1', 'x86_64'`) and (`'1.17.1', 'x86_64'`) were added to `PPF_FAST_PAIRS`. The workers test (5 CPUs,
`HEP_SIMCAL_PPF_WORKERS` 1, 4 and 16) passed in the same job.

## After: the task's commit against the baseline (job 8207252)

hpa-wn20, AMD EPYC 9654, one job: the benchmark commit 16599628c (the base code) and the frozen commit 5bcd52e49, run one
after the other on the same node, 3 repetitions, full sizes; BLAS and OpenMP threads 1. The base run had one CPU; the run at
5bcd52e49 had five (for fast-4; every other variant is single-threaded). The same job's end-of-package steps passed (no
failure at 5bcd52e49 that the base lacks).

| Case | Base (Python / scipy) | 5bcd52e49 Python / scipy | 5bcd52e49 fast path or g4sim_digi | Speed-up against base |
|---|---|---|---|---|
| digitize-2k-off | 0.682 ms/event | 0.664 ms/event | g4sim_digi 0.0483 ms/event | 14.1x |
| digitize-2k-on | 0.666 ms/event | 0.724 ms/event | g4sim_digi 0.0520 ms/event | 12.8x |
| eval-g4sim-10k (warm median) | 9.04 s | 6.51 s (WP2) | g4sim_digi 1.27 s (first 2.98 s) | 1.39x Python; 7.1x g4sim_digi |
| eval-quantile-10k (warm median) | 13.99 s | 11.47 s (WP2) | hybrid 1.78 s (first 3.56 s) | 1.22x Python; 7.9x hybrid |
| toy-reference-500 | 5.62 s | 5.95 s | fast-1 2.86 s, fast-4 1.91 s | 1.96x fast-1; 2.94x fast-4 |
| toy-reference-1000 | 11.11 s | 11.85 s | fast-1 5.72 s, fast-4 3.63 s | 1.94x fast-1; 3.06x fast-4 |
| toy-reference-2000 | 22.24 s | 23.19 s | fast-1 11.38 s, fast-4 7.36 s | 1.95x fast-1; 3.02x fast-4 |

- The toy's `V_std` (sha256 of the first repetition) is the same for base scipy, scipy, fast-1 and fast-4 at each B
  (b15c7ff5, 0f1b5a20, b6d631a1): the fast path changes the time only. The scipy row at 5bcd52e49 forces the plain call
  (empty version list); it is 4 to 7 % slower than the base, which is not explained here. On a listed pair the default is
  the fast path with `HEP_SIMCAL_PPF_WORKERS` workers (default 1).
- The g4sim_digi rows carry the label "G5 not confirmed": the evaluator runs the binary only through
  `HEP_G4SIM_DIGI_BIN` until the maintainer confirms G5. The digitize rows time the binary run only (job and bin files are
  written outside the timing).
- Supporting run, not judged: job 8206563 (hpa-wn23, commit f6cf66ee5, before the benchmark fix) gave the same picture
  (digitize 12x and 11x, evaluation 6.9x and 7.9x, toy 2.1x through the listed default path).

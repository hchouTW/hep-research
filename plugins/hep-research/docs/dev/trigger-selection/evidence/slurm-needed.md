# Work that belongs in a Slurm job

No evidence study needs a job: every full run finished on the login node. The longest are `rate_gate_design.py` (30
minutes on one core, 1 GB) and `accidental_rate_checks.py` (20 minutes on one core); `emulation_gate_design.py` takes about 16
minutes with 2 processes.

One item must be **repeated** in a job, because its result depends on the machine:

- P1 kernel time on the gate machine, in the same job as the optimizer, on an exclusive node or with the CPU model and
  core count recorded. One core, 1 GB memory, about 1 minute of CPU time:
  `OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 "$PY" trigger_kernel_benchmark.py --results-file "$OUT/trigger_kernel_benchmark.json"`
  (run in this folder). The committed value was measured on the shared login node and is only indicative.

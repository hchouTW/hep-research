#!/bin/bash
# One part of run_all_checks.py in a detached run worktree (task Section A4). Needs WT, EXPECTED_SHA, PKG, PART, N (shards), PY.
#SBATCH --job-name=hepmeas-checks
#SBATCH --partition=edr1-al9_short_serial
#SBATCH --account=ams
#SBATCH --nodes=1 --ntasks=1
#SBATCH --no-requeue
#SBATCH --exclude=hpa-wn06,hpa-wn07,hpa-wn08,hpa-wn09,hpa-wn23
WR=/ceph/sharedfs/work/AMS/hsinyichou/hep-measurement
JOB=${SLURM_ARRAY_JOB_ID:-$SLURM_JOB_ID}; K=${SLURM_ARRAY_TASK_ID:-1}
OUT=$WR/$PKG/out/$JOB/$PART-$K; mkdir -p "$OUT" || exit 2
export TMPDIR="/var/tmp/hepmeas-$USER-$SLURM_JOB_ID"; mkdir -p "$TMPDIR" || exit 2
trap 'rm -rf "$TMPDIR"' EXIT
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
export HEP_MODULE_TIMEOUT=1800 HEP_AMS_OPTIONAL_TIMEOUT=2400; unset HEP_SLOW_TESTS
check(){ H=$(git -C "$WT" rev-parse HEAD) || exit 2; P=$(git -C "$WT" --no-optional-locks status --porcelain --untracked-files=all | wc -l)
  echo "$1 $(date -u +%FT%TZ) $(hostname -s) head $H tree $(git -C "$WT" rev-parse 'HEAD^{tree}') porcelain $P" | tee -a "$OUT/record.txt"
  [ "$H" = "$EXPECTED_SHA" ] && [ "$P" = 0 ] || { echo "HEAD or tree mismatch" | tee -a "$OUT/record.txt"; exit 2; }; }
check start
cd "$WT/plugins/hep-research" || exit 2
"$PY" -c 'import sys,numpy,scipy;print(sys.version.split()[0],numpy.__version__,scipy.__version__)' | tee -a "$OUT/record.txt"
S=(); [ "${N:-1}" -gt 1 ] && S=(--shard "$K/$N")
"$PY" tools/run_all_checks.py --part "$PART" "${S[@]}" --jobs "$SLURM_CPUS_PER_TASK" --no-cli --out "$OUT/run"; rc=$?
echo "$rc" > "$OUT/exit_code" || exit 2
check end
[ "$rc" -le 1 ] && exit 0 || exit "$rc"

#!/bin/bash
# FUP6-DOM8 coverage study: one array task = one range of items of grid_rule_coverage.prereg.json (section "tasks").
# Submit from a clean detached worktree at the freeze commit, on the shared file system:
#   sbatch --array=0,535          grid_rule_coverage.sbatch PLUGIN_ROOT RESULTS_DIR     (pilot, its items count)
#   sbatch --array=1-534,536-569%50    grid_rule_coverage.sbatch PLUGIN_ROOT RESULTS_DIR     (the rest)
# The same task again continues after its last finished item, a finished one ends at once. No automatic requeue: the
# prereg limits what may be submitted again ("resubmission_rule"). --output and --error can be given on the command line.
#SBATCH --job-name=fup6-dom8-coverage
#SBATCH --account=ams
#SBATCH --partition=edr1-al9_short_serial
#SBATCH --exclude=hpa-wn06,hpa-wn07,hpa-wn08,hpa-wn09,hpa-wn23
#SBATCH --no-requeue
#SBATCH --export=NONE
#SBATCH --cpus-per-task=1
#SBATCH --mem=2000M
#SBATCH --time=01:00:00
set -euo pipefail
PLUGIN=$1 RESULTS=$2 T=$SLURM_ARRAY_TASK_ID
PYTHON=${3:-/ceph/work/AMS/hsinyichou/hep-detector-reco/env/py313/bin/python3}
STUDY=$PLUGIN/docs/dev/hep-statistics-plan/studies/FUP6-DOM8
POINT_ITEMS=29960 POINT_CHUNK=56 GRID_ITEMS=70 GRID_CHUNK=2
POINT_TASKS=$(((POINT_ITEMS + POINT_CHUNK - 1) / POINT_CHUNK))
if ((T < POINT_TASKS)); then
    START=$((T * POINT_CHUNK)) STOP=$((START + POINT_CHUNK)) LAST=$POINT_ITEMS
else
    START=$((POINT_ITEMS + (T - POINT_TASKS) * GRID_CHUNK)) STOP=$((START + GRID_CHUNK)) LAST=$((POINT_ITEMS + GRID_ITEMS))
fi
((STOP <= LAST)) || STOP=$LAST
((START < STOP)) || { echo "task $T is outside the plan" >&2; exit 2; }
unset PYTHONPATH PYTHONHOME PYTHONSTARTUP PYTHONUSERBASE
export PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 GIT_OPTIONAL_LOCKS=0
TMPDIR=$(mktemp -d /var/tmp/fup6-dom8-XXXXXX)
export TMPDIR
trap 'rm -rf "$TMPDIR"' EXIT
mkdir -p "$RESULTS/items" "$RESULTS/times"
NAME=$(printf 'task-%04d' "$T")
echo "task $T items [$START, $STOP) on $(hostname)"
"$PYTHON" "$STUDY/grid_rule_coverage.py" run --prereg "$STUDY/grid_rule_coverage.prereg.json" --start "$START" \
    --stop "$STOP" --out "$RESULTS/items/$NAME.jsonl" --times "$RESULTS/times/$NAME.txt"

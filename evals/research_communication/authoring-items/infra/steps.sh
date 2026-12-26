# Sourced by run-er2.sh and run-stats.sh: batches spread over at most 8 Slurm jobs, merged, and run again when the output check refuses them.
# Needs PY, WR, INFRA. Batches are picked for a rerun by the check alone, never by their verdicts; old output stays in RUNS-redoK.
spread() { # NAME MODEL ITEMS RUNS SCRIPT JOBS EXTRA...
  local name=$1 model=$2 items=$3 runs=$4 script=$5 jobs=$6 k i; shift 6
  local b=(${ONLY:-$(cd "$items"; command ls -d */*/b*)}) stamp=$(date +%s)
  for k in $(seq 0 $((jobs-1))); do
    local o=""; for i in $(seq $k $jobs $((${#b[@]}-1))); do o=$o,${b[$i]}; done
    [ -n "$o" ] && { $PY "$INFRA/launch_step.py" --step "$name-$stamp-$k" --wr "$WR" -- $script run --items "$items" --runs "$runs" --model $model --only "${o#,}" "$@" || true; } &
  done; wait
}
until_reset() { local t; t=$($PY -c "import json;print(int(json.load(open('$WR/usage-window.json'))['five_hour']['resets_at'])+180)"); echo "usage window full: waiting until $(date -u -d @$t +%FT%TZ)"; while [ "$(date +%s)" -lt "$t" ]; do sleep 60; done; }
merged() { # NAME MODEL ITEMS RUNS SCRIPT JOBS "MERGE ARGS" EXTRA...     at most 4 reruns; exit 3 with what is still open
  local name=$1 model=$2 items=$3 runs=$4 script=$5 jobs=$6 margs=$7 k=0 w=0 held out redo r; shift 7
  while [ -d "$runs-redo$((k+1))" ]; do k=$((k+1)); done
  while :; do
    out=$($PY "$INFRA/$script" merge --items "$items" --runs "$runs" $margs) && { echo "$name merged after $k reruns"; return 0; }
    redo=$(echo "$out" | $PY -c 'import json,sys; print(" ".join(json.load(sys.stdin).get("redo") or []))')
    held=""; for r in $redo; do [ -e "$runs/$r/record.json" ] || held="$held $r"; done
    if [ -n "$held" ]; then w=$((w+1)); [ $w -le 6 ] || return 3; [ $w -eq 1 ] && [ "$k" -eq 0 ] && [ ! -d "$runs" ] || until_reset; ONLY="$held" spread $name $model "$items" "$runs" $script $jobs "$@"; continue; fi
    k=$((k+1)); [ -n "$redo" ] && [ $k -le 4 ] || { echo "$name: open after 4 reruns: $out" | cut -c1-2000; return 3; }
    for r in $redo; do mkdir -p "$runs-redo$k/$(dirname $r)"; mv "$runs/$r" "$runs-redo$k/$r"; done
    ONLY="$redo" spread $name $model "$items" "$runs" $script $jobs "$@"
  done
}

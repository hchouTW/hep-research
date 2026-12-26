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
until_reset() { # waits only when the usage guard would hold a launch
  local t; t=$($PY -c 'import sys;from pathlib import Path;sys.path.insert(0,sys.argv[1]);from e0 import window;print(int(window.pause_until(Path(sys.argv[2]),0.8) or -180)+180)' "$INFRA" "$WR")
  [ "$t" -gt "$(date +%s)" ] || return 0
  [ "$t" -lt $(($(date +%s)+21600)) ] || { echo "usage window full until $(date -u -d @$t +%FT%TZ): start the command again then"; return 3; }
  echo "usage window full: waiting until $(date -u -d @$t +%FT%TZ)"; while [ "$(date +%s)" -lt "$t" ]; do sleep 60; done
}
once() { # DIR COMMAND...     runs COMMAND --out DIR.new and moves it to DIR; nothing when DIR exists, so a stop in the middle leaves no half plan
  [ -d "$1" ] || { rm -rf -- "$1.new"; "${@:2}" --out "$1.new"; [ ! -d "$1.new" ] || mv "$1.new" "$1"; }
}
merged() { # NAME MODEL ITEMS RUNS SCRIPT JOBS "MERGE ARGS" EXTRA...     at most 4 reruns of a batch, then --give-up; LAST: what merge printed
  local name=$1 model=$2 items=$3 runs=$4 script=$5 jobs=$6 margs=$7 w=0 held redo again n r; shift 7
  while :; do
    LAST=$($PY "$INFRA/$script" merge --items "$items" --runs "$runs" $margs) && { echo "$name merged"; return 0; }
    redo=$(echo "$LAST" | $PY -c 'import json,sys; print(" ".join(json.load(sys.stdin).get("redo") or []))')
    [ -n "$redo" ] || { echo "$name: merge failed: $LAST" | cut -c1-2000; return 3; }
    held=""; again=""
    for r in $redo; do
      n=1; while [ -d "$runs-redo$n/$r" ]; do n=$((n+1)); done
      if [ ! -e "$runs/$r/record.json" ]; then
        held="$held $r"  # not run yet, or its job died with the node
        [ ! -d "$runs/$r" ] || { mkdir -p "$runs-lost/$(dirname $r)"; mv "$runs/$r" "$runs-lost/$r-$(date +%s)"; }
      elif [ $n -le 4 ]; then again="$again $r"; mkdir -p "$runs-redo$n/$(dirname $r)"; mv "$runs/$r" "$runs-redo$n/$r"; fi
    done
    if [ -n "$held" ]; then w=$((w+1)); [ $w -le 8 ] || { echo "$name: batches without a record after 8 tries; start the command again"; return 3; }; [ $w -eq 1 ] || until_reset || return 3; fi
    if [ -z "$held$again" ]; then
      LAST=$($PY "$INFRA/$script" merge --items "$items" --runs "$runs" $margs --give-up) || return 3
      echo "$name: 4 reruns used, the refused items have no vote of this grader: $LAST" | cut -c1-600; return 0
    fi
    ONLY="$held $again" spread $name $model "$items" "$runs" $script $jobs "$@"
  done
}
uncalibrated() { # SLOTS     CASE/SLOT of the graders in LAST that failed the calibration and have no replacement yet
  echo "$LAST" | $PY -c 'import json,sys; c=json.load(sys.stdin)["calibration"]; print(" ".join(k for k,v in sorted(c.items()) if not v["passed"] and k.split("/")[1] in sys.argv[1].split(",") and k+"r" not in c))' "$1"
}
same_launch() { # FILE     FILE.new becomes FILE; refused when an earlier launch had another commit, prompt or option
  if [ -f "$1" ] && ! cmp -s "$1" "$1.new"; then echo "this launch differs from the first one: nothing submitted"; exit 2; fi
  mv "$1.new" "$1"
}

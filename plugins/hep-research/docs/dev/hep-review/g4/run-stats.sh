#!/bin/bash
# Every command of E-S1 (suite g2) and E-S2 (suite g4), with every option. Run from a checkout of the frozen files.
#   run-stats.sh SUITE instances          g2 only: rebuild the 16 published instances
#   run-stats.sh SUITE launch FINAL_HEAD STEP | status | digests
#   run-stats.sh SUITE grade FINAL_HEAD   g4: after the reveal
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd -P); TOP=$(cd "$HERE/../../../../../.." && pwd -P); REPO=${REPO:-$TOP}; INFRA=$TOP/evals/research_communication/authoring-items/infra
WR=${WR:-$HOME/.local/state/hep-research/review-precision}; source "$WR/env.sh"; export WR PYTHONDONTWRITEBYTECODE=1
source "$INFRA/steps.sh"; PILOT=$HERE/../pilot; SUITE=$1; SONNET=claude-sonnet-5-5; OPUS=claude-opus-5-5
case $SUITE in
g2) S=${SEALED:-$WR/sealed}/statistics-single-page; INST=$S/instances; GOLD=$PILOT/g2/expected; CAL=$PILOT/g2; INS=$PILOT/grader-instructions.md; TRIALS=1; PLANSEED=20261226; CAP=20; HELD="" ;;
g4) S=${SEALED:-$WR/sealed}/statistics-multi-step-g4; INST=$S/public/instances; GOLD=$S/private/gold; CAL=$S/private/calibration; INS=$PILOT/g2x/grader-instructions.md; TRIALS=3; PLANSEED=20261227; CAP=60; HELD=--held-out ;;
*) sed -n 2,6p "$0"; exit 2 ;;
esac
O=$S/outputs; D=$S/grading
case $2 in
instances) mkdir -p "$S"; $PY "$PILOT/make_pilot_instances.py" --seed 14b0e3a9d3ff573d --out "$S" ;;
launch)
  $PY "$INFRA/freeze.py" check; mkdir -p "$O"; chmod 700 "$O"; C=$(git -C "$REPO" rev-parse --verify "$3^{commit}")
  [ -f "$S/plan.json" ] || $PY "$INFRA/run_trials.py" plan --cases "$(cd "$INST"; command ls | paste -sd,)" --trials $TRIALS --seed $PLANSEED $HELD --out "$S/plan.json"
  printf '{"order":null,"arms":{"B":{"script":"stats_review.py","plan":"%s","outputs":"%s","args":["--suite","%s","--instances","%s","--repo","%s","--commit","%s","--model","%s","--host-profile","claude-code-cli-linux","--store-root","/var/tmp","--budget-usd","5","--budget-cap-usd","%s","--wall-s","1800","--credential","token-file","--network","api-only","--rerun-no-response"]}}}\n' \
    "$S/plan.json" "$O" "$SUITE" "$INST" "$REPO" "$C" "$OPUS" $CAP > "$S/launch.json.new"
  same_launch "$S/launch.json"
  $PY "$INFRA/launch_trials.py" submit --launch "$S/launch.json" --step "$4" --wr "$WR" --concurrency 8 ;;
status) $PY "$INFRA/launch_trials.py" status --launch "$S/launch.json" ;;
digests)
  $PY "$INFRA/freeze.py" check; $PY "$INFRA/check_run.py" reviews --launch "$S/launch.json" --list "$HERE/review-digests-$SUITE.txt" --write ;;
grade)
  $PY "$INFRA/freeze.py" check; C=$(git -C "$REPO" rev-parse --verify "$3^{commit}"); mkdir -p "$D"
  $PY "$INFRA/check_run.py" reviews --launch "$S/launch.json" --list "$HERE/review-digests-$SUITE.txt"
  grep -q "\"$C\"" "$S/launch.json" || { echo "the reviews were made with another commit"; exit 2; }
  [ $SUITE = g2 ] || $PY "$INFRA/seal_stats.py" verify --author "$S" --commitments "$HERE/commitments.json"
  slot() { $PY "$INFRA/launch_step.py" --step "stats-$SUITE-$1-$(date +%s)" --wr "$WR" -- stats_review.py grade --out "$D/items" --slot $1 --runs "$D/grades" --instructions "$INS" --model $2; }
  $PY "$INFRA/stats_review.py" collect --plan "$S/plan.json" --outputs "$O" --run "$D/run"
  $PY "$INFRA/stats_review.py" items --suite $SUITE --repo "$REPO" --commit $C --run "$D/run" --gold "$GOLD" --calibration "$CAL" --out "$D/items"
  slot g1 $SONNET & a=$!; slot g2 $SONNET & b=$!; wait $a; wait $b
  final=""; left=""  # a grader that fails the calibration is replaced once; if that fails too, the result says "not calibrated"
  for n in 1 2 3 4 5 6 7 8; do
    rc=0; out=$($PY "$INFRA/stats_review.py" combine --out "$D/items" --runs "$D/grades" --calibration "$CAL" $final $left) || rc=$?; echo "$out"
    case $rc in
    0) break ;;
    1) for s in $(echo "$out" | $PY -c 'import json,sys; print(*json.load(sys.stdin)["failed"])'); do
         if [ -e "$D/grades/${s}r/record.json" ]; then final=--final; elif [ $s = g3 ]; then slot g3r $OPUS; else slot ${s}r $SONNET; fi; done ;;
    3) if [ -e "$D/grades/g3r/record.json" ]; then left=--give-up-open; elif [ -e "$D/grades/g3/record.json" ]; then slot g3r $OPUS; else slot g3 $OPUS; fi ;;  # two third graders, then unadjudicated
    *) exit $rc ;;
    esac
  done
  [ $rc = 0 ] || exit $rc
  $PY "$INFRA/stats_review.py" score --suite $SUITE --repo "$REPO" --commit $C --run "$D/run" --gold "$GOLD" --out "$D/items"
  $PY "$INFRA/stats_review.py" extra --out "$D/items" --runs "$D/grades" --outputs "$O" ;;
*) sed -n 2,6p "$0"; exit 2 ;;
esac

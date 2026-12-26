#!/bin/bash
# Every command of E-S1 (suite g2) and E-S2 (suite g4), with every option. Run from a checkout of the frozen files.
#   run-stats.sh SUITE instances          g2 only: rebuild the 16 published instances
#   run-stats.sh SUITE launch FINAL_HEAD STEP | status | digests
#   run-stats.sh SUITE grade FINAL_HEAD   g4: after the reveal
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd -P); TOP=$(cd "$HERE/../../../../../.." && pwd -P); REPO=${REPO:-$TOP}; INFRA=$TOP/evals/research_communication/authoring-items/infra
WR=${WR:-$HOME/.local/state/hep-research/review-precision}; source "$WR/env.sh"; export WR PYTHONDONTWRITEBYTECODE=1
PILOT=$HERE/../pilot; SUITE=$1; SONNET=claude-sonnet-5-5; OPUS=claude-opus-5-5
case $SUITE in
g2) S=${SEALED:-$WR/sealed}/statistics-single-page; INST=$S/instances; GOLD=$PILOT/g2/expected; CAL=$PILOT/g2; INS=$PILOT/grader-instructions.md; TRIALS=1; PLANSEED=20261226; CAP=20; HELD="" ;;
g4) S=${SEALED:-$WR/sealed}/statistics-multi-step-g4; INST=$S/public/instances; GOLD=$S/private/gold; CAL=$S/private/calibration; INS=$PILOT/g2x/grader-instructions.md; TRIALS=3; PLANSEED=20261227; CAP=60; HELD=--held-out ;;
*) sed -n 2,6p "$0"; exit 2 ;;
esac
O=$S/outputs; D=$S/grading
case $2 in
instances) mkdir -p "$S"; $PY "$PILOT/make_pilot_instances.py" --seed 14b0e3a9d3ff573d --out "$S" ;;
launch)
  mkdir -p "$O"; chmod 700 "$O"; C=$(git -C "$REPO" rev-parse "$3^{commit}")
  $PY "$INFRA/run_trials.py" plan --cases "$(cd "$INST"; command ls | paste -sd,)" --trials $TRIALS --seed $PLANSEED $HELD --out "$S/plan.json"
  printf '{"order":null,"arms":{"B":{"script":"stats_review.py","plan":"%s","outputs":"%s","args":["--suite","%s","--instances","%s","--repo","%s","--commit","%s","--model","%s","--host-profile","claude-code-cli-linux","--store-root","/var/tmp","--budget-usd","5","--budget-cap-usd","%s","--wall-s","1800","--credential","token-file","--network","api-only"]}}}\n' \
    "$S/plan.json" "$O" "$SUITE" "$INST" "$REPO" "$C" "$OPUS" $CAP > "$S/launch.json"
  $PY "$INFRA/launch_trials.py" submit --launch "$S/launch.json" --step "$4" --wr "$WR" --concurrency 8 ;;
status) $PY "$INFRA/launch_trials.py" status --launch "$S/launch.json" ;;
digests)
  $PY "$INFRA/launch_trials.py" status --launch "$S/launch.json" > /dev/null || { echo "reviews are left"; exit 3; }
  (cd "$O" && find . -name DIGESTS -print0 | LC_ALL=C sort -z | xargs -0 sha256sum) > "$HERE/review-digests-$SUITE.txt"; wc -l < "$HERE/review-digests-$SUITE.txt" ;;
grade)
  C=$(git -C "$REPO" rev-parse "$3^{commit}"); mkdir -p "$D"
  [ $SUITE = g2 ] || $PY "$INFRA/seal_stats.py" verify --author "$S" --commitments "$HERE/commitments.json"
  slot() { $PY "$INFRA/launch_step.py" --step "stats-$SUITE-$1-$(date +%s)" --wr "$WR" -- stats_review.py grade --out "$D/items" --slot $1 --runs "$D/grades" --instructions "$INS" --model $2; }
  $PY "$INFRA/stats_review.py" collect --plan "$S/plan.json" --outputs "$O" --run "$D/run"
  $PY "$INFRA/stats_review.py" items --suite $SUITE --repo "$REPO" --commit $C --run "$D/run" --gold "$GOLD" --calibration "$CAL" --out "$D/items"
  slot g1 $SONNET & a=$!; slot g2 $SONNET & b=$!; wait $a; wait $b
  rc=0; $PY "$INFRA/stats_review.py" combine --out "$D/items" --runs "$D/grades" --calibration "$CAL" || rc=$?
  if [ $rc = 3 ]; then slot g3 $OPUS; $PY "$INFRA/stats_review.py" combine --out "$D/items" --runs "$D/grades" --calibration "$CAL"; elif [ $rc != 0 ]; then exit $rc; fi
  $PY "$INFRA/stats_review.py" score --suite $SUITE --repo "$REPO" --commit $C --run "$D/run" --gold "$GOLD" --out "$D/items"
  $PY "$INFRA/stats_review.py" extra --out "$D/items" --runs "$D/grades" --outputs "$O" ;;
*) sed -n 2,6p "$0"; exit 2 ;;
esac

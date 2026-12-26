#!/bin/bash
# Every command of E-R2 after the build, with every option. Run from a checkout of the frozen files.
#   run-er2.sh launch FINAL_HEAD STEP    submit the reviews (again with a new STEP for what is left); STEP names the Slurm folder
#                                        Refuses another FINAL_HEAD or prompt than the first launch, and any changed frozen file
#   run-er2.sh status | digests          counts; review-digests.sha256, committed before the private part is decrypted (the list itself
#                                        names what arm A leaves out, so it stays in the sealed folder until then)
#   run-er2.sh grade SEED                after the reveal: checks of every digest, then grading, materiality, decision, cross-check.
#                                        A stop is continued with the same command and SEED
# SEALED: another folder than WR/sealed, for tests.
#   run-er2.sh sheets SEED               24 findings for the user to judge; collect: their agreement with the readers
# SEED: a number drawn at the reveal, noted in the ledger; it orders batches and numbers, and no result depends on choosing it.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd -P); INFRA=$(cd "$HERE/../infra" && pwd -P); TOP=$(cd "$HERE/../../../.." && pwd -P); REPO=${REPO:-$TOP}
WR=${WR:-$HOME/.local/state/hep-research/review-precision}; source "$WR/env.sh"; export WR PYTHONDONTWRITEBYTECODE=1
S=${SEALED:-$WR/sealed}/manuscript-review-2; PUB=$S/public; PRIV=$S/private; O=$S/outputs; D=$S/grading
BASE_COMMIT=0a581a062880cf647f5795aa83f2f225f4d4d3d1
DOC=$TOP/plugins/hep-research/docs/dev/review-precision; CARD=$WR/snap/base-cards/manuscript.md; CB=$DOC/codebook.md,$DOC/adjudication-codebook.md
SONNET=claude-sonnet-5-5; OPUS=claude-opus-5-5
source "$INFRA/steps.sh"
arm() { # COMMIT PROMPT CAP
  printf '["--cases-root","%s","--repo","%s","--commit","%s","--model","%s","--prompt","%s","--host-profile","claude-code-cli-linux","--store-root","/var/tmp","--budget-usd","15","--budget-cap-usd","%s","--wall-s","7200","--credential","token-file","--network","api-only","--rerun-no-response"]' "$PUB" "$REPO" "$1" "$OPUS" "$2" "$3"
}
frozen() { $PY "$INFRA/freeze.py" check; $PY "$INFRA/check_run.py" cards --build "$HERE/build.json" --cards "$WR/snap/base-cards"; }
seed() { case $1 in ''|*[!0-9]*) echo "SEED is a number"; exit 2 ;; esac; [ -f "$D/seed" ] || echo "$1" > "$D/seed"; [ "$(cat "$D/seed")" = "$1" ] || { echo "the grading was started with SEED $(cat "$D/seed")"; exit 2; }; }
case $1 in
launch)
  frozen; mkdir -p "$O"; chmod 700 "$O"; FINAL=$(git -C "$REPO" rev-parse --verify "$2^{commit}")
  $PY "$INFRA/check_run.py" files --digests "$HERE/digests.json" "$S"/plan/{plan-A.json,plan-B.json,order.json}
  printf '{"order":"%s","arms":{"A":{"script":"run_trials.py","plan":"%s","outputs":"%s","args":%s},"B":{"script":"run_trials.py","plan":"%s","outputs":"%s","args":%s}}}\n' \
    "$S/plan/order.json" "$S/plan/plan-A.json" "$O/A" "$(arm $BASE_COMMIT "$HERE/../manuscript-review/coordinator-prompt.md" 400)" \
    "$S/plan/plan-B.json" "$O/B" "$(arm "$FINAL" "$HERE/../manuscript-review/coordinator-prompt-precision.md" 950)" > "$S/launch.json.new"
  same_launch "$S/launch.json"
  $PY "$INFRA/launch_trials.py" submit --launch "$S/launch.json" --step "$3" --wr "$WR" --concurrency 8 ;;
status) $PY "$INFRA/launch_trials.py" status --launch "$S/launch.json" ;;
digests)
  frozen; $PY "$INFRA/check_run.py" reviews --launch "$S/launch.json" --list "$S/review-digests.txt" --write
  (cd "$S" && sha256sum review-digests.txt) > "$HERE/review-digests.sha256" ;;
grade)
  mkdir -p "$D"; chmod 700 "$D"; seed "${2:-}"; J=8
  C="--outputs A=$O/A --outputs B=$O/B --plan A=$S/plan/plan-A.json --plan B=$S/plan/plan-B.json --private $PRIV --seed $2 --calibration-min 0.85"
  G="--cases-root $PUB --private $PRIV"; K="--cases-root $PUB --codebook $CB --card $CARD"; M="$G --grades $D/grades --calibration-min 0.85 --max-unsupported 0"
  frozen; (cd "$S" && sha256sum --quiet -c "$HERE/review-digests.sha256")
  $PY "$INFRA/check_run.py" reviews --launch "$S/launch.json" --list "$S/review-digests.txt"
  $PY "$INFRA/check_run.py" files --digests "$HERE/digests.json" "$PRIV"/_nonces/sealing/{manifest.json,commitments.json} "$S"/plan/{plan-A.json,plan-B.json,order.json}
  $PY "$INFRA/seal.py" verify "$S" --commitments "$PRIV/_nonces/sealing/commitments.json"
  $PY "$INFRA/corpus.py" $C --out "$D/corpus.jsonl" --trials-out "$D/trials.jsonl"
  # NAME MODEL ITEMS RUNS SLOTS SEED PLAN-OPTIONS: plan, grade, and replace once every grader that fails the calibration
  graded() {
    local name=$1 model=$2 items=$3 runs=$4 slots=$5 sd=$6 x; shift 6
    once "$items" $PY "$INFRA/grade_items.py" plan --corpus "$D/corpus.jsonl" $G --seed $sd --batch 12 --slots $slots "$@"
    command ls -d "$items"/*/*/b* >/dev/null 2>&1 || return 0
    merged $name $model "$items" "$runs" grade_items.py $J "$M" $G
    local new; new=$(uncalibrated $slots); [ -n "$new" ] || return 0
    for x in $new; do
      once "$items.replace-${x/\//-}" $PY "$INFRA/grade_items.py" plan --corpus "$D/corpus.jsonl" $G --seed $((sd+100)) --batch 12 --cases ${x%/*} --slots ${x#*/}r "$@"
      [ ! -d "$items.replace-${x/\//-}/${x}r" ] || cp -r "$items.replace-${x/\//-}/${x}r" "$items/$x.tmp-r"
      [ ! -d "$items/$x.tmp-r" ] || mv "$items/$x.tmp-r" "$items/${x}r"
    done
    merged $name-r $model "$items" "$runs" grade_items.py $J "$M" $G
  }
  graded er2-g $SONNET "$D/items" "$D/item-runs" g1,g2 $(($2+1))
  graded er2-h $OPUS "$D/items3" "$D/item-runs3" g3 $(($2+2)) --splits "$D/grades"
  $PY "$INFRA/corpus.py" $C --grades "$D/grades" --open-against B --out "$D/graded.jsonl" --trials-out "$D/trials.jsonl"
  read_by() { # SLOT MODEL SEED PLAN-OPTIONS
    local slot=$1 model=$2 sd=$3; shift 3
    once "$D/cause-$slot" $PY "$INFRA/classify.py" plan --corpus "$D/graded.jsonl" --seed $sd --slot $slot --batch 14 --kinds control "$@"
    [ -d "$D/cause-$slot" ] || mkdir "$D/cause-$slot"
    merged er2-c-$slot $model "$D/cause-$slot" "$D/cause-runs-$slot" classify.py $J "--cases-root $PUB --corpus $D/graded.jsonl --slot $slot --out $D/causes-$slot.jsonl" $K
  }
  read_by sonnet $SONNET $(($2+3)); read_by opus $OPUS $(($2+4)); read_by third $OPUS $(($2+5)) --splits "$D/causes-sonnet.jsonl,$D/causes-opus.jsonl"
  $PY "$INFRA/classify.py" combine --readers "$D/causes-sonnet.jsonl,$D/causes-opus.jsonl,$D/causes-third.jsonl" --kinds control --open-against B --trials "$D/trials.jsonl" --out "$D/items.jsonl"
  $PY "$INFRA/score.py" --items "$D/items.jsonl" --trials "$D/trials.jsonl" --out "$D/result.json" --seed 1 --boot 9999 --alpha 0.05 --max-failed 2
  once "$D/groups" $PY "$INFRA/crosscheck.py" groups-plan --items "$D/items.jsonl" --seed $(($2+6))
  for n in 1 2 3 4 5; do
    $PY "$INFRA/crosscheck.py" groups-score --items "$D/items.jsonl" --trials "$D/trials.jsonl" --groups "$D/groups" --out "$D/groups.json" && break
    [ $n -lt 5 ] || { $PY "$INFRA/crosscheck.py" groups-score --items "$D/items.jsonl" --trials "$D/trials.jsonl" --groups "$D/groups" --out "$D/groups.json" --without-invalid; break; }
    until_reset; $PY "$INFRA/launch_step.py" --step "er2-groups-$(date +%s)" --wr "$WR" --hours 3 -- crosscheck.py groups-run --groups "$D/groups" --cases-root "$PUB" --model $OPUS || true
  done ;;
sheets) seed "${2:-}"; $PY "$INFRA/crosscheck.py" sheets --items "$D/items.jsonl" --trials "$D/trials.jsonl" --cases-root "$PUB" --out "$D/user-sheets" --seed $(($2+7)) --per-cell 4 ;;
collect) $PY "$INFRA/crosscheck.py" collect --sheets "$D/user-sheets" --out "$D/user-agreement.json" ;;
*) sed -n 2,14p "$0"; exit 2 ;;
esac

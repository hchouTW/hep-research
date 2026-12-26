#!/bin/bash
# Every command of E-R2 after the build, with every option. Run from a checkout of the frozen files.
#   run-er2.sh launch FINAL_HEAD STEP    submit the reviews (again with a new STEP for what is left); STEP names the Slurm folder
#   run-er2.sh status | digests          counts; the digest of every review, committed before the private part is decrypted
#   run-er2.sh grade SEED                after the reveal: grading, materiality, cross-check, decision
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
  printf '["--cases-root","%s","--repo","%s","--commit","%s","--model","%s","--prompt","%s","--host-profile","claude-code-cli-linux","--store-root","/var/tmp","--budget-usd","15","--budget-cap-usd","%s","--wall-s","7200","--credential","token-file","--network","api-only"]' "$PUB" "$REPO" "$1" "$OPUS" "$2" "$3"
}
case $1 in
launch)
  mkdir -p "$O"; chmod 700 "$O"
  (cd "$S/plan" && $PY -c 'import hashlib,json,sys;d=json.load(open(sys.argv[1]));bad=[f for f in ("plan-A.json","plan-B.json","order.json") if hashlib.sha256(open(f,"rb").read()).hexdigest()!=d[f]];sys.exit(f"plan differs from the committed digest: {bad}" if bad else 0)' "$HERE/digests.json")
  printf '{"order":"%s","arms":{"A":{"script":"run_trials.py","plan":"%s","outputs":"%s","args":%s},"B":{"script":"run_trials.py","plan":"%s","outputs":"%s","args":%s}}}\n' \
    "$S/plan/order.json" "$S/plan/plan-A.json" "$O/A" "$(arm $BASE_COMMIT "$HERE/../manuscript-review/coordinator-prompt.md" 400)" \
    "$S/plan/plan-B.json" "$O/B" "$(arm "$(git -C "$REPO" rev-parse "$2^{commit}")" "$HERE/../manuscript-review/coordinator-prompt-precision.md" 950)" > "$S/launch.json"
  $PY "$INFRA/launch_trials.py" submit --launch "$S/launch.json" --step "$3" --wr "$WR" --concurrency 8 ;;
status) $PY "$INFRA/launch_trials.py" status --launch "$S/launch.json" ;;
digests)
  $PY "$INFRA/launch_trials.py" status --launch "$S/launch.json" > /dev/null || { echo "reviews are left"; exit 3; }
  (cd "$O" && find A B -name DIGESTS -print0 | LC_ALL=C sort -z | xargs -0 sha256sum) > "$HERE/review-digests.txt"; wc -l < "$HERE/review-digests.txt" ;;
grade)
  mkdir -p "$D"; chmod 700 "$D"; J=8
  C="--outputs A=$O/A --outputs B=$O/B --plan A=$S/plan/plan-A.json --plan B=$S/plan/plan-B.json --private $PRIV --seed $2 --calibration-min 0.85"
  G="--cases-root $PUB --private $PRIV"; K="--cases-root $PUB --codebook $CB --card $CARD"
  $PY "$INFRA/seal.py" verify "$S" --commitments "$PRIV/_nonces/sealing/commitments.json"
  $PY "$INFRA/corpus.py" $C --out "$D/corpus.jsonl" --trials-out "$D/trials.jsonl"
  [ -d "$D/items" ] || $PY "$INFRA/grade_items.py" plan --corpus "$D/corpus.jsonl" $G --out "$D/items" --seed $(($2+1)) --batch 12 --slots g1,g2
  merged er2-g $SONNET "$D/items" "$D/item-runs" grade_items.py $J "$G --grades $D/grades --calibration-min 0.85 --max-unsupported 0" $G
  [ -d "$D/items3" ] || $PY "$INFRA/grade_items.py" plan --corpus "$D/corpus.jsonl" $G --out "$D/items3" --seed $(($2+2)) --batch 12 --splits "$D/grades"
  ! command ls -d "$D"/items3/*/*/b* >/dev/null 2>&1 || merged er2-h $OPUS "$D/items3" "$D/item-runs3" grade_items.py $J "$G --grades $D/grades --calibration-min 0.85 --max-unsupported 0" $G
  $PY "$INFRA/corpus.py" $C --grades "$D/grades" --out "$D/graded.jsonl" --trials-out "$D/trials.jsonl"
  n=3; for m in $SONNET $OPUS; do s=${m#claude-}; s=${s%%-*}
    [ -d "$D/cause-$s" ] || $PY "$INFRA/classify.py" plan --corpus "$D/graded.jsonl" --out "$D/cause-$s" --seed $(($2+n)) --slot $s --batch 14 --kinds control
    merged er2-c-$s $m "$D/cause-$s" "$D/cause-runs-$s" classify.py $J "--cases-root $PUB --corpus $D/graded.jsonl --slot $s --out $D/causes-$s.jsonl" $K; n=$((n+1)); done
  [ -d "$D/cause-third" ] || $PY "$INFRA/classify.py" plan --corpus "$D/graded.jsonl" --out "$D/cause-third" --seed $(($2+5)) --slot third --batch 14 --kinds control --splits "$D/causes-sonnet.jsonl,$D/causes-opus.jsonl"
  merged er2-t $OPUS "$D/cause-third" "$D/cause-runs-third" classify.py $J "--cases-root $PUB --corpus $D/graded.jsonl --slot third --out $D/causes-third.jsonl" $K
  $PY "$INFRA/classify.py" combine --readers "$D/causes-sonnet.jsonl,$D/causes-opus.jsonl,$D/causes-third.jsonl" --kinds control --out "$D/items.jsonl"
  $PY "$INFRA/crosscheck.py" groups-plan --items "$D/items.jsonl" --out "$D/groups" --seed $(($2+6))
  $PY "$INFRA/launch_step.py" --step "er2-groups-$(date +%s)" --wr "$WR" --hours 3 -- crosscheck.py groups-run --groups "$D/groups" --cases-root "$PUB" --model $OPUS
  $PY "$INFRA/crosscheck.py" groups-score --items "$D/items.jsonl" --trials "$D/trials.jsonl" --groups "$D/groups" --out "$D/groups.json"
  $PY "$INFRA/score.py" --items "$D/items.jsonl" --trials "$D/trials.jsonl" --out "$D/result.json" --seed 1 --boot 9999 --alpha 0.05 ;;
sheets) $PY "$INFRA/crosscheck.py" sheets --items "$D/items.jsonl" --trials "$D/trials.jsonl" --cases-root "$PUB" --out "$D/user-sheets" --seed $(($2+7)) --per-cell 4 ;;
collect) $PY "$INFRA/crosscheck.py" collect --sheets "$D/user-sheets" --out "$D/user-agreement.json" ;;
*) sed -n 2,9p "$0"; exit 2 ;;
esac

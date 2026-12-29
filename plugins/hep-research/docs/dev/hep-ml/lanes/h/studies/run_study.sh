#!/bin/bash
# run_study.sh TASK OUT_FOLDER : one of the five parts of the study, 4 processes; afterwards: omnifold_study.py judge OUT_FOLDER --out result.json
set -e
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
study="${PY:-python3} -B $(dirname "$0")/omnifold_study.py run"
case $1 in
  0) rows="A1 A2 B1 C1 D4" ;;
  1) rows="D1 D2 D3 A2-torch B1-torch" ;;
  2) $study E1 --toys 0 100 --processes 4 --out "$2/part-E1-0.json"; exit ;;
  3) $study E1 --toys 100 200 --processes 4 --out "$2/part-E1-1.json"; exit ;;
  4) $study F1 --out "$2/part-F1.json"; exit ;;
esac
for row in $rows; do
  SECONDS=0
  $study "$row" --processes 4 --out "$2/part-$row.json"
  echo "$row: $SECONDS s"
done

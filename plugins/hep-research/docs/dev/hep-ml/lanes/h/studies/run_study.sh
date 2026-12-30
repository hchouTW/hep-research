#!/bin/bash
# run_study.sh TASK OUT_FOLDER : one of the parts 0 to 4 and 6 to 10 of the study, 4 processes; afterwards: omnifold_study.py,
# support_study.py and drift_study.py judge OUT_FOLDER --out FILE
set -e
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
study="${PY:-python3} -B $(dirname "$0")/omnifold_study.py run"
support="${PY:-python3} -B $(dirname "$0")/support_study.py run"
drift="${PY:-python3} -B $(dirname "$0")/drift_study.py run"
case $1 in
  0) rows="A1 A2 B1 C1 D4" ;;
  1) rows="D1 D2 D3 A2-torch B1-torch" ;;
  2) $study E1 --toys 0 100 --processes 4 --out "$2/part-E1-0.json"; exit ;;
  3) $study E1 --toys 100 200 --processes 4 --out "$2/part-E1-1.json"; exit ;;
  4) $study F1 --out "$2/part-F1.json"; exit ;;
  6) for row in V1 V2; do $support $row "$2" --processes 4; done; exit ;;
  7) for row in V3 V4; do $support $row "$2" --processes 4; done; exit ;;
  8) $drift W1 "$2" --processes 4; exit ;;
  9) $drift W1-torch "$2" --processes 4; exit ;;
  10) $drift W4b "$2" --processes 4; exit ;;
  5) rows="C1 D4" ;;  # repeated after a fault in the reference of C1, which had also stopped D4
esac
for row in $rows; do
  SECONDS=0
  $study "$row" --processes 4 --out "$2/part-$row.json"
  echo "$row: $SECONDS s"
done

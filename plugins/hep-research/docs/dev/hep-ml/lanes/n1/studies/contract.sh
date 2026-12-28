# Script contract of domain_shift_report.py (G8). Usage: contract.sh PYTHON WORK_DIR, in plugins/hep-research
PY=$1; w=$2; mkdir -p $w; D=skills/hep-ml/scripts/domain_shift_report.py; bad=0
$PY - $w <<'P'
import sys, numpy as np
w, g = sys.argv[1], np.random.default_rng(1)
np.savez(w+"/a.npz", a=g.normal(size=2000), b=g.normal(size=2000), run=np.repeat(np.arange(20),100))
np.savez(w+"/s.npz", a=g.normal(1,1,2000), b=g.normal(size=2000), run=np.repeat(np.arange(20),100))
np.savez(w+"/few.npz", a=g.normal(size=500), b=g.normal(size=500), run=np.repeat(np.arange(5),100))
np.savez(w+"/nan.npz", a=np.full(10,np.nan), b=np.ones(10), run=np.arange(10))
P
mkdir -p $w/hide; echo 'raise ImportError("hidden for this check")' > $w/hide/xgboost.py
t() { want=$1; status=$2; shift 2; rm -f $w/block.json; out=$("$@" --features a,b --control-sample c --domain-shift-out $w/block.json 2>$w/err); rc=$?
  got=$(echo "$out" | $PY -c 'import json,sys; d=json.load(sys.stdin); print(d["status"], d.get("status_label"), d.get("verdict"))' 2>&1); tb=$(grep -c Traceback $w/err)
  ok=ok; [ $rc = $want ] && [ "${got%% *}" = "$status" ] && [ $tb = 0 ] || { ok=WRONG; bad=1; }
  [ $want -ge 2 ] && [ $status != incomplete ] && [ -e $w/block.json ] && { ok="WRONG: wrote a file"; bad=1; }; echo "$ok exit $rc: $got | ${*:3}" | sed "s#$w/##g"; }
R="$PY -B $D --reference $w/a.npz"
t 0 ok $R --target $w/a.npz --group-column run
t 1 failed $R --target $w/s.npz --group-column run --status synthetic
t 3 incomplete $R --target $w/few.npz --group-column run
t 2 rejected $R --target $w/nan.npz
t 2 rejected $R --target $w/none.npz
t 2 rejected $R --target $w/a.npz --pairs a:z
t 2 rejected $R --target $w/a.npz --alpha 2
t 2 rejected $R --target $w/a.npz --group-column run --resamples 5
t 2 rejected $R --target $w/a.npz --target-group-column nope
t 2 rejected $R --target $w/a.npz --classifier tree
t 3 missing-dependency env PYTHONPATH=$w/hide $R --target $w/a.npz --classifier bdt
t 0 ok $R --target $w/a.npz --classifier bdt
exit $bad

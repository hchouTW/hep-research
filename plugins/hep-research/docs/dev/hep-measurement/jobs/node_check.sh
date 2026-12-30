#!/bin/bash
#SBATCH --job-name=hepmeas-nodecheck
#SBATCH --partition=edr1-al9_short_serial
#SBATCH --account=ams
#SBATCH --nodes=1 --ntasks=1 --cpus-per-task=1 --mem=2000M --time=00:10:00
#SBATCH --no-requeue
#SBATCH --exclude=hpa-wn06,hpa-wn07,hpa-wn08,hpa-wn09,hpa-wn23
#SBATCH --output=/ceph/sharedfs/work/AMS/hsinyichou/hep-measurement/integration/logs/%x-%j.out
rc=0; ck(){ if eval "$2"; then echo "ok   $1"; else echo "FAIL $1"; rc=1; fi; }
echo "node $(hostname -s)"
ck "repository path" '[ "$(git -C "$WT" rev-parse --show-toplevel)" = "$WT" ]'
ck "commit $SHA" '[ "$(git -C "$WT" rev-parse HEAD)" = "$SHA" ]'
ck "work root path" '[ -d "$WR/baseline" ]'
git --version
ck "interpreter" '"$PY" -c "import sys,numpy,scipy;print(sys.version.split()[0],numpy.__version__,scipy.__version__);sys.exit(sys.version_info<(3,13))"'
ck "write in work root" 'echo x > "$WR/integration/tmp/w-$SLURM_JOB_ID" && rm "$WR/integration/tmp/w-$SLURM_JOB_ID"'
echo "TMPDIR=${TMPDIR:-unset}"; df -h /var/tmp | tail -1
ck "/var/tmp has 2 GB" '[ "$(df --output=avail -k /var/tmp | tail -1)" -gt 2097152 ]'
for m in sympy pyhf iminuit uproot jsonschema yaml hypothesis torch; do "$PY" -c "import $m;print('$m',getattr($m,'__version__','?'))" 2>/dev/null || echo "$m absent"; done
echo "rc $rc"; exit $rc

"""Shifts without and with offsets in 20 runs of 100 rows beside 40 or 28 runs of 50 (seeds [20261801, case, i]), 100 toys each; added after the counted run."""
import sys, importlib.util, collections
sys.path[:0]=['.','skills/hep-ml/scripts',sys.argv[1]]
import numpy as np, domain_shift_report as d, one_sided_study as o
c=0
for many in (28,40):
  for off in (0.0,0.3):
    for mv in (0.2,0.3,0.5):
        c+=1; n=collections.Counter()
        for i in range(100):
            r=np.random.default_rng([20261801,c,i]); s=[]
            for g,m,v in ((many,50,0.),(20,100,mv)):
                k=np.arange(g).repeat(m); s.append((o.in_rows(r,g*m,None,2,0.,v,off,k),np.ones(g*m),k))
            out=d.compare_samples(*s[0],*s[1],['x0','x1'],alpha=.05,seed=i,same_group_kind=False)
            n[out['verdict']]+=1; n['before']+= out['verdict']=='shift' or any('may miss' in t.get('detail','') for t in out['not_run'])
        print(f"20 runs of 100 beside {many} of 50, offsets {off}, shift {mv}",dict(n),flush=True)

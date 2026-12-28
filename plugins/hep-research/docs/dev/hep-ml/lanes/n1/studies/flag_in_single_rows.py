"""Verdicts for a flag in 1% against 4% of 2,000 single rows per sample, 100 comparisons (lane N1). SYNTHETIC. Usage: flag_in_single_rows.py PLUGIN_ROOT,
where the plugin root may hold an older domain_shift_report.py: 33407bfa9 found 29 of 100, 6f98cec3a 100 of 100."""
import sys; sys.path.insert(0,sys.argv[1]); import numpy as np
from tests.skills.hep_ml.test_domain_shift_verdict import report, columns
rng=np.random.default_rng(98); n=0; N=100
for _ in range(N):
    a,b=(columns(np.c_[(rng.random(2000)<p).astype(float),rng.normal(size=2000)]) for p in (.01,.04))
    n+=report(a,b)[1]["shift_detected"] is True
print("found",n,"of",N)

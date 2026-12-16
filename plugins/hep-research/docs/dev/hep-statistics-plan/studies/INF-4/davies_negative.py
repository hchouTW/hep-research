"""INF-4 study davies_negative: the fixed-position half mixture used for the global p-value of a bump scan fails (the
Davies negative test of task spec Part B section 6.2 INF-4). Development record (source repository only). The
configuration is in davies_negative.prereg.json; the code is that of boundary_mixture.py in this folder (one script
for both preregistrations), run with this preregistration.

  run --prereg P --start A --stop B --out F   items A <= i < B; additive counts only
  verdict --prereg P --merged M               the preregistered verdict
All inputs SYNTHETIC.
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import boundary_mixture  # noqa: E402

if __name__ == "__main__":
    sys.exit(boundary_mixture.main())

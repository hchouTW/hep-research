"""TST-1 study power: the power curves of the two-sample tests (task spec Part B section 6.3 TST-1, acceptance).
Development record (source repository only). The configurations are in power.prereg.json; the code is that of
uniformity.py in this folder (one script for both preregistrations), run with this preregistration.

  run --prereg P --start A --stop B --out F   items A <= i < B; additive counts only
  verdict --prereg P --merged M               "recorded" when every configuration has its toys (no pass or fail)
All inputs SYNTHETIC.
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import uniformity  # noqa: E402

if __name__ == "__main__":
    sys.exit(uniformity.main())

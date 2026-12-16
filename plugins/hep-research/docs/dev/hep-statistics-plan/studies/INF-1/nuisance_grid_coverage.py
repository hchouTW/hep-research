"""INF-1 study nuisance_grid_coverage (task spec Part B section 6.2 INF-1; rules in
nuisance_grid_coverage2.prereg.json, code in neyman_coverage_common.py). Development record (source repository only).

  run --prereg P --start A --stop B --out F   items A <= i < B; additive counts only
  verdict --prereg P --merged M               the preregistered verdict (CMB-2 pattern; login node)
All inputs SYNTHETIC.
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from neyman_coverage_common import all_keys, main, run, toy_count, verdict  # noqa: E402,F401

if __name__ == "__main__":
    sys.exit(main())

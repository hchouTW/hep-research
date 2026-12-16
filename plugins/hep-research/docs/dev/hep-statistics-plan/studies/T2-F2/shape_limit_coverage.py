"""T2-F2 study shape_limit_coverage: 95% CL upper-limit coverage of likelihood_limits.py shape-limit --cls-toys end to
end through the tool (task spec Part B section 7.1 item 2; rules in shape_limit_coverage.prereg.json, code in
toy_cls_coverage_common.py). Development record (source repository only).

  run --prereg P --start A --stop B --out F   items A <= i < B; additive counts only
  verdict --prereg P --merged M               the preregistered verdict (CMB-2 pattern; login node)
All inputs SYNTHETIC.
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from toy_cls_coverage_common import main_for, run_shape_limit, verdict  # noqa: E402,F401

run = run_shape_limit
main = main_for(run_shape_limit)

if __name__ == "__main__":
    sys.exit(main())

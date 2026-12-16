"""T2-F2 study profile_cls_coverage: 95% CL upper-limit coverage of likelihood_limits.py profile-cls end to
end through the tool (task spec Part B section 7.1 item 2; rules in profile_cls_coverage.prereg.json, code in
toy_cls_coverage_common.py). Development record (source repository only).

  run --prereg P --start A --stop B --out F   items A <= i < B; additive counts only
  verdict --prereg P --merged M               the preregistered verdict (CMB-2 pattern; login node)
All inputs SYNTHETIC.
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from toy_cls_coverage_common import main_for, run_profile_cls, verdict  # noqa: E402,F401

run = run_profile_cls
main = main_for(run_profile_cls)

if __name__ == "__main__":
    sys.exit(main())

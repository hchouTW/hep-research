"""T2-F3 study profile_significance_toy_size: size of the toy p-value of likelihood_limits.py profile-significance end
to end through the tool (task spec Part B section 7.1 item 2, read as the size of a test; rules in
profile_significance_toy_size.prereg.json, code in size_study_common.py). Development record (source repository
only).

  run --prereg P --start A --stop B --out F   items A <= i < B; additive counts only
  verdict --prereg P --merged M               the preregistered verdict (login node)
All inputs SYNTHETIC.
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from size_study_common import main_for, run_profile_significance, verdict  # noqa: E402,F401

run = run_profile_significance
main = main_for(run_profile_significance)

if __name__ == "__main__":
    sys.exit(main())

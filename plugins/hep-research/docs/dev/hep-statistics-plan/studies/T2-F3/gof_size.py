"""T2-F3 study gof_size: size of the toy-calibrated p-value of sensitivity_and_gof.py gof end to end through the tool
(task spec Part B section 7.1 item 2, read as the size of a test; rules in gof_size.prereg.json, code in
size_study_common.py). Development record (source repository only).

  run --prereg P --start A --stop B --out F   items A <= i < B; additive counts only
  verdict --prereg P --merged M               the preregistered verdict (login node)
All inputs SYNTHETIC.
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from size_study_common import main_for, run_gof, verdict  # noqa: E402,F401

run = run_gof
main = main_for(run_gof)

if __name__ == "__main__":
    sys.exit(main())

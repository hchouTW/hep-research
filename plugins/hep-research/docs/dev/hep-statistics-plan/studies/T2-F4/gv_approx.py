"""T2-F4 study gv_approx: the Gross-Vitells global p-value of look_elsewhere.py gross-vitells (the tool's q0 scan,
upcrossing count and formula) against brute-force toys at global p = 0.1, 1e-2 and 1e-3 on two 1D scans (narrow and
wide signal), by the R1 approximation rule, with the local p without trials factor as the negative control (task spec
Part B R2 rule and T2 follow-up plan section T2-F4; rules in gv_approx.prereg.json, code in lee_study_common.py).
Development record (source repository only).

  run --prereg P --start A --stop B --out F   items A <= i < B; additive counts only
  verdict --prereg P --merged M               the preregistered verdict (login node)
All inputs SYNTHETIC.
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from lee_study_common import gv_run, gv_verdict, main_for  # noqa: E402

run, verdict = gv_run, gv_verdict
main = main_for(gv_run, gv_verdict, "T2-F4 look_elsewhere.py gross-vitells approximation study")

if __name__ == "__main__":
    sys.exit(main())

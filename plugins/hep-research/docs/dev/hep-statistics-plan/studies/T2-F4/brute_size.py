"""T2-F4 study brute_size: size and calibration of the global p-value of look_elsewhere.py brute, end to end through
the tool, on three 1D scans (low-count, narrow and wide signal) under the background-only hypothesis (task spec Part B
section 7.1 item 2, read as the size of a test; rules in brute_size.prereg.json, code in lee_study_common.py).
Development record (source repository only).

  run --prereg P --start A --stop B --out F   items A <= i < B; additive counts only
  verdict --prereg P --merged M               the preregistered verdict (login node)
All inputs SYNTHETIC.
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from lee_study_common import brute_run, brute_verdict, main_for  # noqa: E402

run, verdict = brute_run, brute_verdict
main = main_for(brute_run, brute_verdict, "T2-F4 look_elsewhere.py brute size study")

if __name__ == "__main__":
    sys.exit(main())

"""FUP4-DOM9 study recovery3: the third recovery study of amplitude_and_angular.py, after the first-order bias
correction of amplitude-fit (user decision 2026-12-19, "DOM-9: further bias study"). Unbiased recovery, pull widths
and coverage of the four operations, and the size of the MC-integration term of the amplitude fit (task spec Part B
section 6.8 DOM-9 acceptance; coverage part of the section 7.1 test set). Development record (source repository
only).

The toys and the verdict are those of DOM-9-recovery2, unchanged: this script loads
docs/dev/hep-statistics-plan/studies/DOM-9/recovery2.py (which loads recovery.py from its folder) and calls its run()
(through recovery.py's run() and one_toy()), verdict() and sizing(). Every item is one toy index j and runs all six
configurations: toy j of configuration c (preregistration order) is drawn with
numpy.random.default_rng(toy_ensemble.toy_seed(seed + c, j)). The tool's default output is read, so the amplitude
configurations test the bias-corrected "parameters" and their total error. Only the preregistration (seed, items,
decision rule) differs from DOM-9-recovery2.

  run --prereg P --start A --stop B --out F   items A <= i < B; writes additive counts only
  verdict --prereg P --merged M               the preregistered verdict from the merged counts (login node)
  sizing --prereg P                           the sizing at the nominal C (no toys)
All inputs SYNTHETIC.
"""
import importlib.util
import sys
from pathlib import Path

sys.dont_write_bytecode = True
_spec = importlib.util.spec_from_file_location(
    "dom9_recovery2", Path(__file__).resolve().parents[1] / "DOM-9" / "recovery2.py")
rec2 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rec2)

if __name__ == "__main__":
    sys.exit(rec2.main())

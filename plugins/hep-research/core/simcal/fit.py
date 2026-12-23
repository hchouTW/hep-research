"""Compatibility path of core.simulator_inference.fit (the fit component of the simulator-inference engine, moved out
of core/simcal in FUP4-R3B, hep-statistics R3 option A, user decision 2026-12-20). Importing core.simcal.fit gives that
module itself (the same object, so its attributes, patches and state are shared) and issues one DeprecationWarning
naming the new path. Kept for at least one release (docs/maintenance.md, "Moved core modules"); import
core.simulator_inference.fit instead.
"""
from __future__ import annotations

import importlib
import sys
import warnings

warnings.warn("core.simcal.fit moved to core.simulator_inference.fit; the old path is a deprecated alias"
              " kept for at least one release: import core.simulator_inference.fit",
              DeprecationWarning, stacklevel=2)
sys.modules[__name__] = importlib.import_module("core.simulator_inference.fit")

#!/usr/bin/env python3
"""Compatibility path of the simulator-inference engine, which moved to core/simulator_inference/engine.py
(hep-statistics R3b, Part B section 4 R3). Importing core.simcal.engine gives that module itself (the same object, so
its attributes, patches and state are shared); running this file runs its command line:
  python3 core/simcal/engine.py check --input table.json [--applicability FILE]
is the same as python3 core/simulator_inference/engine.py check ... (module --help there).
"""
from __future__ import annotations
if __name__ == "__main__":  # hep-research interpreter guard (tests/tools/test_python_compat.py)
    import sys as _sys
    from pathlib import Path as _Path
    _sys.dont_write_bytecode = True
    _root = str(_Path(__file__).resolve().parents[2])
    if _root not in _sys.path:
        _sys.path.insert(0, _root)
    try:
        from core.interpreter_guard import guard as _guard
    except ImportError:  # copied outside the plugin
        pass
    else:
        _guard()

import importlib
import sys

if __name__ == "__main__":
    sys.exit(importlib.import_module("core.simulator_inference.engine").main())
else:
    sys.modules[__name__] = importlib.import_module("core.simulator_inference.engine")

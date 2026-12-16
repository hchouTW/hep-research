"""hep_statistics: the Python API of the hep-statistics skill (R9), a thin layer over the command-line tools.

Every entry point runs the same command-line entry as `python3 <tool> ...` (the module's `__main__` block, in this
process) and returns its exit code and the exact bytes it printed, so an API result and a CLI result are identical
byte for byte (the R9 tests compare them). Nothing is recomputed, rounded or
relabelled here: the status, labels, applicability block and assumption ledger are the tool's own.

    import sys; sys.path.insert(0, "<plugin root>/skills/hep-statistics/scripts")
    import hep_statistics as hs
    r = hs.cls_limit(n=2, b=3.7, cl=0.95)       # same as: python3 core/stats/poisson_diagnostics.py cls-limit ...
    r.exit_code, r.json["status"], r.argv

Modules: api (entry points of the Step 0 default tools, run, Result), formats (one front end to the format readers
and the registry of every reader, with its owner), root_objects (TGraphAsymmErrors and TMatrixDSym readers; uproot
or PyROOT, both optional). Standard library only at import; a tool needs what its CLI needs.
Reference: skills/hep-statistics/references/python-api.md.
"""
from __future__ import annotations

import sys

if sys.version_info < (3, 13):  # pyproject.toml requires-python; the tools' interpreter guard needs the same
    raise ImportError("hep_statistics needs Python 3.13 or later (pyproject.toml requires-python)")

from .api import ENTRY_POINTS, Result, entry_point, run  # noqa: E402
from .api import *  # noqa: E402,F401,F403  (the named entry points listed in api.__all__)
from . import api as _api  # noqa: E402

__all__ = ["ENTRY_POINTS", "Result", "entry_point", "run", *_api.NAMES]

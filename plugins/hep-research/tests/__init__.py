"""The test package. A caller's HEP_RESEARCH_REPRODUCIBLE (core/repro.py) is cleared on import, so the suite runs the
same whether or not the switch is exported; a test that needs the switch turns it on itself (repro.on() or its own
child environment)."""
import os

os.environ.pop("HEP_RESEARCH_REPRODUCIBLE", None)

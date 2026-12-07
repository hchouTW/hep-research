"""The test package. A caller's HEP_RESEARCH_REPRODUCIBLE (core/repro.py) is cleared on import, so the suite runs the
same whether or not the switch is exported; a test that needs the switch turns it on itself (repro.on() or its own
child environment)."""
import os

os.environ.pop("HEP_RESEARCH_REPRODUCIBLE", None)

# Hypothesis (an optional test-only dependency) keeps its example database and caches in .hypothesis/ under the
# current directory, even with database=None (charmap and constants caches). They go to a per-user folder of the
# temporary directory instead (tempfile.gettempdir(), which follows TMPDIR), so that test runs, batch runs included,
# leave the worktree unchanged (hep-statistics T1). Without hypothesis nothing happens here.
try:
    from hypothesis.configuration import set_hypothesis_home_dir as _set_hypothesis_home
except ImportError:  # pragma: no cover - hypothesis not installed
    pass
else:
    import tempfile as _tempfile

    _set_hypothesis_home(os.path.join(_tempfile.gettempdir(), f"hep-research-hypothesis-{getattr(os, 'getuid', lambda: 0)()}"))

"""Reproducible runs: one switch, HEP_RESEARCH_REPRODUCIBLE=1, under which the tools and example writers round floats
to 12 significant digits and write no host details, so committed outputs regenerate to the same bytes on another
platform in most cases (and to the same numbers within 1e-12 relative in all; tests compare numerically).

The switch is on only when the variable is exactly "1"; any other value, or none, is off. A normal run (switch off)
keeps full precision and the real platform: nothing changes for users. The example run.py scripts turn it on for the
duration of a run (on()); everything else reads it with reproducible().

round_floats rounds a copy of a JSON-like tree (dicts, lists, tuples): each finite float becomes float(f"{x:.12g}");
ints, bools, strings, None and non-finite floats are left as they are. Round before a value is used, written or
hashed, never after: a later read of the written file then gives the same value and the same digests.
environment() is the host block of a run record: the real values normally, a fixed host-neutral value under the
switch. Standard library only.
"""
from __future__ import annotations

import contextlib
import math
import os
import platform as _platform

VARIABLE = "HEP_RESEARCH_REPRODUCIBLE"
DIGITS = 12
NOT_RECORDED = "reproducible run (not recorded)"


def reproducible() -> bool:
    """True when HEP_RESEARCH_REPRODUCIBLE is exactly "1"."""
    return os.environ.get(VARIABLE) == "1"


@contextlib.contextmanager
def on():
    """Turn the switch on for the duration of a with-block (and the subprocesses started in it), then restore the
    previous value, so an example's main() called from a test leaves the test process as it found it."""
    old = os.environ.get(VARIABLE)
    os.environ[VARIABLE] = "1"
    try:
        yield
    finally:
        if old is None:
            os.environ.pop(VARIABLE, None)
        else:
            os.environ[VARIABLE] = old


def round_float(x: float) -> float:
    """x to DIGITS significant digits; a non-finite x unchanged."""
    return float(f"{x:.{DIGITS}g}") if math.isfinite(x) else x


def round_floats(tree):
    """A copy of tree with every finite float rounded to DIGITS significant digits (module docstring); bool and int
    are not floats here. Tuples come back as lists, as json writes them."""
    if isinstance(tree, float):
        return round_float(tree)
    if isinstance(tree, dict):
        return {k: round_floats(v) for k, v in tree.items()}
    if isinstance(tree, (list, tuple)):
        return [round_floats(v) for v in tree]
    return tree


def maybe_round(tree):
    """round_floats(tree) under the switch, else tree itself."""
    return round_floats(tree) if reproducible() else tree


def environment(*, python: bool = True, platform: bool = True, **packages: str) -> dict:
    """The host block of a run record: python (platform.python_version()), platform (platform.platform(terse=True))
    and the given package versions (name=version), each only when asked for. Under the switch every value is
    host-neutral: python "3", every other field NOT_RECORDED; the keys stay, so a record keeps its shape."""
    rep = reproducible()
    env = {}
    if python:
        env["python"] = "3" if rep else _platform.python_version()
    if platform:
        env["platform"] = NOT_RECORDED if rep else _platform.platform(terse=True)
    for name, version in packages.items():
        env[name] = NOT_RECORDED if rep else version
    return env


def host_value(value: str) -> str:
    """A single host detail (a package version, a platform string): value normally, NOT_RECORDED under the switch."""
    return NOT_RECORDED if reproducible() else value

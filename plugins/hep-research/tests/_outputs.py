"""Comparing a fresh run with committed output: the plugin and contracts versions that wrote a file record provenance, not a
result, so neither a release nor a contracts bump regenerates outputs (docs/maintenance.md). Everything else stays compared."""

WRITER_KEYS = ("plugin", "contracts")
TOP_LEVEL_KEYS = ("plugin_version", "contract_version")


def without_writer_versions(doc):
    """doc without the versions that wrote it, in versions and at the top level; the input is not changed."""
    def strip(node):
        if isinstance(node, dict):
            return {k: ({x: strip(y) for x, y in v.items() if x not in WRITER_KEYS} if k == "versions" and isinstance(v, dict)
                        else strip(v)) for k, v in node.items() if k not in TOP_LEVEL_KEYS}
        return [strip(v) for v in node] if isinstance(node, list) else node
    return strip(doc)


def written_by_a_supported_contract(version: str, current: str) -> bool:
    """A committed output may be older than the contracts, within the same major version, and never newer."""
    written, now = (tuple(int(part) for part in text.split(".")) for text in (version, current))
    return written[0] == now[0] and written <= now


# --- numeric comparison of a fresh run with committed output (H-XPLAT) ---------------------------------------------
# Committed outputs are regenerated under HEP_RESEARCH_REPRODUCIBLE=1 (core/repro.py): floats rounded to 12 significant
# digits, no host details. Rounding makes the bytes the same on most hosts, not all: two C libraries whose last bits
# differ can straddle a rounding boundary and write neighbouring 12-digit values. So a test compares numbers, not bytes.

import fnmatch  # noqa: E402
import math  # noqa: E402
import re  # noqa: E402

REL = 1e-12
_TOKEN = re.compile(r"(\s+|[,;:=()\[\]{}<>|\"'`])")


def _number(x):
    """x as a float when it is a JSON number (bool is not), else None."""
    return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) else None


def _token_number(t: str):
    """t as a float when it is a printed float (a decimal point or an exponent; not inf or nan, not a digest or an
    integer), else None."""
    if (not t or len(t) > 32 or not any(c.isdigit() for c in t) or not any(c in ".eE" for c in t)
            or any(c.isalpha() and c not in "eE" for c in t)):
        return None
    try:
        return float(t)
    except ValueError:
        return None


def _rounding_step(v: float) -> float:
    """One unit in the 12th significant digit of v: what two hosts may differ by after core/repro rounding."""
    return 10.0 ** (math.floor(math.log10(v)) - 11) if v > 0 else 0.0


def numbers_close(a: float, b: float, rel: float = REL, abs_tol: float = 0.0) -> bool:
    """|a - b| within rel of the larger magnitude, abs_tol, or one rounding step at 12 significant digits (with
    room for the binary representation of the two decimals; two steps fail)."""
    if a == b or (math.isnan(a) and math.isnan(b)):
        return True
    if not (math.isfinite(a) and math.isfinite(b)):
        return False
    big = max(abs(a), abs(b))
    return abs(a - b) <= max(rel * big, abs_tol, 1.5 * _rounding_step(big))


def _tolerance(path: str, rel: float, abs_tol: float, overrides) -> tuple[float, float]:
    for pattern, tol in (overrides or {}).items():
        if fnmatch.fnmatchcase(path, pattern):
            return tol.get("rel", rel), tol.get("abs", abs_tol)
    return rel, abs_tol


def numeric_differences(fresh, committed, rel: float = REL, abs_tol: float = 0.0, overrides=None,
                        path: str = "$") -> list[str]:
    """Every place where two JSON trees differ: structure (keys, lengths, types) and non-numeric values exactly;
    numbers within rel (default 1e-12) of the larger magnitude, abs_tol, or one step in the 12th significant digit;
    strings equal, or equal token by token where the differing tokens are both numbers within the same tolerance
    (argv, commands and labels carry printed floats). overrides maps a path pattern (fnmatch on "$.key[0].key") to
    {"rel": ..., "abs": ...}; the first match wins. An empty list means the trees agree."""
    r, a_tol = _tolerance(path, rel, abs_tol, overrides)
    if isinstance(fresh, dict) and isinstance(committed, dict):
        if set(fresh) != set(committed):
            return [f"{path}: keys differ {sorted(set(fresh) ^ set(committed))}"]
        return [d for k in fresh for d in numeric_differences(fresh[k], committed[k], rel, abs_tol, overrides,
                                                              f"{path}.{k}")]
    if isinstance(fresh, list) and isinstance(committed, list):
        if len(fresh) != len(committed):
            return [f"{path}: length {len(fresh)} != {len(committed)}"]
        return [d for i, (x, y) in enumerate(zip(fresh, committed))
                for d in numeric_differences(x, y, rel, abs_tol, overrides, f"{path}[{i}]")]
    x, y = _number(fresh), _number(committed)
    if x is not None and y is not None:
        return [] if numbers_close(x, y, r, a_tol) else [f"{path}: {fresh!r} != {committed!r}"]
    if isinstance(fresh, str) and isinstance(committed, str):
        if fresh == committed:
            return []
        ta, tb = _TOKEN.split(fresh), _TOKEN.split(committed)
        if len(ta) == len(tb) and all(p == q or (_token_number(p) is not None and _token_number(q) is not None
                                                 and numbers_close(_token_number(p), _token_number(q), r, a_tol))
                                      for p, q in zip(ta, tb)):
            return []
        return [f"{path}: {fresh!r} != {committed!r}"]
    if type(fresh) is not type(committed) or fresh != committed:
        return [f"{path}: {fresh!r} != {committed!r}"]
    return []


def text_differences(fresh: str, committed: str, rel: float = REL, abs_tol: float = 0.0) -> list[str]:
    """A text output (Markdown, LaTeX) line by line, each line token by token as numeric_differences compares a
    string; a line count that differs is one difference."""
    a, b = fresh.splitlines(), committed.splitlines()
    if len(a) != len(b):
        return [f"line count {len(a)} != {len(b)}"]
    return [f"line {i + 1}: {d.split(': ', 1)[1]}" for i, (x, y) in enumerate(zip(a, b))
            for d in numeric_differences(x, y, rel, abs_tol, path="$")]


def json_file_differences(fresh_path, committed_path, **kw) -> list[str]:
    """numeric_differences of two JSON files (keyword arguments passed on)."""
    import json
    fresh, committed = (json.loads(open(p, encoding="utf-8").read()) for p in (fresh_path, committed_path))
    return numeric_differences(fresh, committed, **kw)

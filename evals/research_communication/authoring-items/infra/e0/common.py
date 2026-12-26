"""Shared helpers of the E0 commands: JSON output, exit codes, digests, ids, the case-folder format."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import sys
from pathlib import Path

OK, FAIL, BAD_INPUT, INCOMPLETE = 0, 1, 2, 3
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$")
VERSIONS = ("baseline", "candidate")
DEFAULT_WR = "~/.local/state/hep-research/paper-quality"
INFRA = Path(__file__).resolve().parent.parent


class InputError(Exception):
    """Bad or missing input (exit 2)."""


class Interrupted(Exception):
    """SIGTERM or SIGINT during a run (Slurm time limit, scancel, Ctrl-C): the run is recorded, the command ends."""


def emit(doc: dict, code: int) -> int:
    print(json.dumps(doc, sort_keys=True))
    return code


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_json(path, doc) -> None:
    Path(path).write_text(json.dumps(doc, indent=1, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


def load_json(path, what: str):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise InputError(f"cannot read {what}: {exc.__class__.__name__}") from None


def check_id(value, what: str) -> str:
    if not isinstance(value, str) or not ID_RE.match(value):
        raise InputError(f"{what} must match {ID_RE.pattern}")
    return value


def tree_lines(root: Path, name: str = "DIGESTS") -> list:
    """Sorted (digest, path) of every regular file below ROOT and of every symlink, to a file or a folder, by its target."""
    lines = []
    for dirpath, dirs, files in os.walk(root):
        dirs.sort()
        for n in sorted(files) + [x for x in dirs if (Path(dirpath) / x).is_symlink()]:
            p = Path(dirpath) / n
            rel = p.relative_to(root).as_posix()
            if rel == name:
                continue
            if p.is_symlink():
                lines.append((sha256_bytes(b"symlink:" + os.readlink(p).encode()), rel))
            elif p.is_file():
                lines.append((sha256_file(p), rel))
    return sorted(lines, key=lambda x: x[1])


def digest_tree(root: Path, name: str = "DIGESTS") -> tuple[str, list]:
    """Write ROOT/NAME in `sha256sum` format over tree_lines(ROOT) and
    return (run digest = sha256 of that file, sorted list of per-file digests). Names stay in the file, not on stdout."""
    lines = tree_lines(root, name)
    text = "".join(f"{d}  {r}\n" for d, r in lines)
    (root / name).write_text(text, encoding="utf-8")
    return sha256_bytes(text.encode()), sorted(d for d, _ in lines)


def infra_digests() -> dict:
    """sha256 of every E0 source file (the runner and adapter digests that get frozen)."""
    out = {}
    for p in sorted(INFRA.rglob("*")):
        if p.is_file() and "tests" not in p.relative_to(INFRA).parts and "__pycache__" not in p.parts \
                and p.suffix in (".py", ".md", ".json"):
            out[p.relative_to(INFRA).as_posix()] = sha256_file(p)
    return out


def load_case(case_dir: Path) -> dict:
    """Case-folder format: CASE_DIR/case.json = {"id", "prompt", "max_turns"?, "budget_usd"?, "kind"?} plus input
    files beside it. The prompt names inputs as /case/<file> and asks for deliverables under /out."""
    doc = load_json(case_dir / "case.json", f"case.json of {case_dir.name}")
    if not isinstance(doc, dict) or not isinstance(doc.get("prompt"), str) or not doc["prompt"].strip():
        raise InputError(f"case {case_dir.name}: case.json needs a non-empty prompt")
    check_id(doc.get("id"), "case id")
    if doc["id"] != case_dir.name:
        raise InputError(f"case {case_dir.name}: id differs from its folder name")
    mt = doc.get("max_turns", 30)
    if not isinstance(mt, int) or not 1 <= mt <= 500:
        raise InputError(f"case {doc['id']}: max_turns must be an integer 1..500")
    b = doc.get("budget_usd")
    if b is not None and (not isinstance(b, (int, float)) or b <= 0):
        raise InputError(f"case {doc['id']}: budget_usd must be positive")
    if doc.get("kind", "answer") not in ("answer", "review"):
        raise InputError(f"case {doc['id']}: kind must be answer or review")
    return {"max_turns": 30, "kind": "answer", **doc}


def wr_env(wr: Path) -> dict:
    """Variables of WR/env.sh (MAIN, WT, ...), parsed without running it; {} when absent."""
    import shlex
    out = {}
    try:
        text = (wr / "env.sh").read_text(encoding="utf-8")
    except OSError:
        return out
    for line in text.splitlines():
        m = re.match(r"^(?:export\s+)?([A-Z_][A-Z0-9_]*)=(.*)$", line.strip())
        if m:
            try:
                words = shlex.split(m.group(2))
            except ValueError:
                continue
            out[m.group(1)] = words[0] if words else ""
    return out


def fail_input(exc: Exception) -> int:
    return emit({"status": "bad-input", "error": str(exc)}, BAD_INPUT)


def main_guard(fn):
    """Run a CLI main: InputError -> exit 2, Interrupted -> exit 3, each with one JSON line."""
    def wrapped(argv=None):
        try:
            return fn(argv)
        except InputError as exc:
            return fail_input(exc)
        except Interrupted as exc:
            return emit({"status": "interrupted", "signal": str(exc)}, INCOMPLETE)
    return wrapped


def python_prefix() -> str:
    """The interpreter prefix as written (bound read-only at that path inside the sandbox)."""
    return os.path.dirname(os.path.dirname(os.path.abspath(sys.executable)))

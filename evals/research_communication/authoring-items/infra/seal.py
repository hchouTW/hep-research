#!/usr/bin/env python3
"""Sealing command (E0 item 3), started by the user on the pinned node (H1(b2)). Layout: AUTHOR/<evaluation>/
{public,private}/<case>/... (private/ may also hold calibration/, ceiling/ and other non-case folders).

  seal.py manifest AUTHOR_EVAL --out MANIFEST.json
      public files of each case with sha256; private files by path only (their digests are the salted commitments)
  seal.py commit AUTHOR_EVAL --out COMMITMENTS.json
      authoring-items/tools/commit_gold.py over private/ (sha256(nonce || file)); the nonces are moved INTO
      private/_nonces/ so they are encrypted with the private archive; then verified at once with verify_gold.py
  seal.py verify AUTHOR_EVAL_OR_DECRYPTED_PRIVATE_PARENT --commitments COMMITMENTS.json
      verify_gold.py over private/ with private/_nonces/ (after the reveal)
  seal.py commands AUTHOR_EVAL --sealed DIR
      prints the commands the user runs to encrypt public/ and private/ as two archives and delete the plaintext;
      this command never sees a passphrase and encrypts nothing itself

Exit codes: 0 ok; 1 verification failed; 2 bad input.
"""
from __future__ import annotations

import argparse
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from e0.common import BAD_INPUT, FAIL, OK, InputError, emit, load_json, main_guard, sha256_file, write_json  # noqa

TOOLS = Path(__file__).resolve().parent.parent / "tools"
NONCES = "_nonces"


def parts(ev: Path) -> tuple[Path, Path]:
    pub, priv = ev / "public", ev / "private"
    if not pub.is_dir() or not priv.is_dir():
        raise InputError("expected <evaluation>/public and <evaluation>/private")
    return pub, priv


def files_of(root: Path) -> list:
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file() or p.is_symlink())


def cmd_manifest(a) -> int:
    pub, priv = parts(Path(a.eval))
    if any(p.is_symlink() for p in [*pub.rglob("*"), *priv.rglob("*")]):
        raise InputError("symlinks are not allowed in the author folder")
    cases = {}
    for f in files_of(pub):
        case, _, rest = f.partition("/")
        cases.setdefault(case, {"public": {}, "private": []})["public"][rest or case] = sha256_file(pub / f)
    other = []
    for f in files_of(priv):
        case, _, rest = f.partition("/")
        if case == NONCES:
            continue
        (cases[case]["private"].append(rest) if case in cases else other.append(f))
    doc = {"schema": "e0-seal-manifest/1", "evaluation": Path(a.eval).name, "cases": cases,
           "private_other": other, "n_public": sum(len(c["public"]) for c in cases.values()),
           "n_private": sum(len(c["private"]) for c in cases.values()) + len(other)}
    write_json(a.out, doc)
    return emit({"status": "ok", "cases": len(cases), "manifest": str(a.out), "manifest_sha256": sha256_file(a.out)},
                OK)


def run_tool(name: str, *args) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-B", str(TOOLS / name), *map(str, args)], capture_output=True, text=True)


def cmd_commit(a) -> int:
    _, priv = parts(Path(a.eval))
    if (priv / NONCES).exists():
        raise InputError("private/_nonces exists already: this folder was committed before")
    if not files_of(priv):
        raise InputError("private/ is empty")
    if Path(a.out).resolve().is_relative_to(Path(a.eval).resolve()):
        raise InputError("--out must lie outside the author folder")
    staging = Path(tempfile.mkdtemp(prefix="nonces-", dir=Path(a.eval)))
    try:
        r = run_tool("commit_gold.py", priv, staging, a.out)
        if r.returncode != 0:
            return emit({"status": "failed", "step": "commit_gold"}, FAIL)
        shutil.move(str(staging), str(priv / NONCES))
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    v = run_tool("verify_gold.py", priv, priv / NONCES, a.out)
    n = len(load_json(a.out, "commitments")["commitments"])
    return emit({"status": "ok" if v.returncode == 0 else "failed", "commitments": n, "out": str(a.out),
                 "commitments_sha256": sha256_file(a.out), "verified": v.returncode == 0},
                OK if v.returncode == 0 else FAIL)


def cmd_verify(a) -> int:
    priv = Path(a.eval) / "private"
    if not (priv / NONCES).is_dir():
        raise InputError("no private/_nonces")
    v = run_tool("verify_gold.py", priv, priv / NONCES, a.commitments)
    lines = v.stdout.splitlines()
    return emit({"status": "ok" if v.returncode == 0 else "failed", "checked": len(lines),
                 "failed": sum(x.startswith("FAIL") for x in lines)}, OK if v.returncode == 0 else FAIL)


def strays(ev: Path) -> list:
    """Anything in the AUTHOR folder (parent of EV) that is not an evaluation folder with public/ and private/
    (for example CLI state an older author mode left): it would survive sealing in plaintext."""
    out = []
    for p in sorted(ev.parent.iterdir()):
        if not (p.is_dir() and not p.is_symlink() and (p / "public").is_dir() and (p / "private").is_dir()):
            out.append(p.name)
        else:
            out += [f"{p.name}/{q.name}" for q in sorted(p.iterdir()) if q.name not in ("public", "private")]
    return out


def cmd_commands(a) -> int:
    ev = Path(a.eval).resolve()
    parts(ev)
    left = strays(ev)
    if left:
        return emit({"status": "findings", "error": "the author folder holds material outside public/ and "
                     "private/ of an evaluation; move it into private/ first", "strays": left}, FAIL)
    sealed = Path(a.sealed)
    tool = next((t for t in ("gpg", "age", "openssl") if shutil.which(t)), None)
    if tool is None:
        return emit({"status": "bad-input", "error": "none of gpg, age, openssl found"}, BAD_INPUT)
    q = shlex.quote
    cmds = [f"mkdir -p {q(str(sealed))} && chmod 700 {q(str(sealed))}"]
    counts = {}
    for part in ("public", "private"):
        arc = str(sealed / f"{part}.tar") + {"gpg": ".gpg", "age": ".age", "openssl": ".enc"}[tool]
        counts[part] = len(files_of(ev / part))
        src = f"tar -C {q(str(ev))} -cf - {part}"
        if tool == "gpg":
            enc, dec = f"gpg --symmetric --cipher-algo AES256 -o {q(arc)}", f"gpg -d {q(arc)}"
        elif tool == "age":
            enc, dec = f"age -p -o {q(arc)}", f"age -d {q(arc)}"
        else:
            enc = f"openssl enc -aes-256-cbc -pbkdf2 -iter 600000 -salt -out {q(arc)}"
            dec = f"openssl enc -d -aes-256-cbc -pbkdf2 -iter 600000 -in {q(arc)}"
        cmds.append(f"{src} | {enc}")
        cmds.append(f"test \"$({dec} | tar -tvf - | grep -c '^-')\" = {counts[part]} && echo {part}-archive-ok")
    cmds.append("# only after both lines printed <part>-archive-ok:")
    cmds.append(f"rm -rf -- {q(str(ev))}")
    cmds.append(f"find {q(str(ev.parent))} -mindepth 1 -print | head  # must print nothing for this evaluation")
    doc = {"status": "ok", "tool": tool, "commands": cmds, "files": counts,
           "note": "type each passphrase at the prompt; never write it to a file, an argument or the environment; use "
                   "a different passphrase for public and private and keep both off this host"}
    return emit(doc, OK)


@main_guard
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("manifest")
    m.add_argument("eval")
    m.add_argument("--out", required=True)
    c = sub.add_parser("commit")
    c.add_argument("eval")
    c.add_argument("--out", required=True)
    v = sub.add_parser("verify")
    v.add_argument("eval")
    v.add_argument("--commitments", required=True)
    k = sub.add_parser("commands")
    k.add_argument("eval")
    k.add_argument("--sealed", required=True)
    a = ap.parse_args(argv)
    return {"manifest": cmd_manifest, "commit": cmd_commit, "verify": cmd_verify, "commands": cmd_commands}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())

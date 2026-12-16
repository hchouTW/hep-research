#!/usr/bin/env python3
"""Author mode (E0 item 9): starts the case author, started by the user on the pinned node.

  author_mode.py start --author AUTHOR --evaluation EVAL --brief BRIEF.md [--engine codex|claude] [--model M]
                       [--codex-bin PATH]
                       [--codex-key-file FILE] [--prompt-extra TEXT] [--mask-inside /author/EVAL/...]...
                       [common sandbox options]

AUTHOR (node-local, e.g. /var/tmp/author; fallback $WR/author) must be a folder of mode 0700 owned by the user. The
sandbox binds AUTHOR writable at /author (the cwd) and the brief read-only at /brief/<name>; nothing of the plugin
snapshot, the worktrees, the main checkout or the rest of WR. The CLI state (fresh CODEX_HOME or CLAUDE_CONFIG_DIR,
HOME, TMPDIR) and the session stream are moved into AUTHOR/<EVAL>/private/_author-cli-state/<session>/ (masked from
the author's own later sessions), so the private archive of `seal.py` encrypts them and its deletion removes them;
nothing of the session stays elsewhere on the host.
Engine codex: `codex exec --skip-git-repo-check --dangerously-bypass-approvals-and-sandbox -C /author -` (bwrap is
the sandbox; Codex's own sandbox cannot nest), key from --codex-key-file as CODEX_API_KEY. Engine claude: the
fallback author (OQ-10), credential as for the runners.
Prints only status and digests. Exit codes: 0 ok; 1 the session failed or the self-test failed; 2 bad input.
"""
from __future__ import annotations

import argparse
import os
import shutil
import stat
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from e0.cli import add_common, resolve, summary  # noqa: E402
from e0.common import FAIL, OK, InputError, check_id, emit, main_guard  # noqa: E402
from e0.sandbox import CredentialBlocked, Spec, default_forbidden, inside, spellings  # noqa: E402
from e0.session import claude_cmd, execute, new_run_dir  # noqa: E402

PROMPT = ("You are the case author. Your brief is {brief}. Write everything under /author following the brief: "
          "public material under /author/{evaluation}/public/<case>/, private material (gold, defect lists, "
          "calibration items) under /author/{evaluation}/private/, the expected calibration verdicts under "
          "/author/{evaluation}/private/calibration-key/. Write nothing else outside /author/{evaluation}/. {extra}")


def check_author(author: Path) -> None:
    st = author.stat()
    if not author.is_dir() or author.is_symlink():
        raise InputError("AUTHOR must be a real folder")
    if stat.S_IMODE(st.st_mode) != 0o700 or st.st_uid != os.getuid():
        raise InputError("AUTHOR must have mode 0700 and belong to the user")


def carve(forbidden: list, keep: Path) -> list:
    """Replace each forbidden root that contains KEEP by its entries along the way (KEEP itself stays allowed)."""
    keep_s = spellings(keep)
    out = []
    for r in forbidden:
        if not any(inside(k, [x]) and k != x for k in keep_s for x in spellings(r)):
            out.append(r)
            continue
        cur = Path(r)
        target = next(Path(k) for k in keep_s if inside(k, spellings(r)))
        while cur != target:
            nxt = target.parts[len(cur.parts)]
            out += [str(cur / n) for n in os.listdir(cur) if n != nxt]
            cur = cur / nxt
    return out


def key_from(path: str) -> tuple:
    p = Path(os.path.expanduser(path))
    if stat.S_IMODE(p.stat().st_mode) & 0o077:
        raise InputError("the key file must be mode 600")
    value = p.read_text(encoding="utf-8").strip()
    if not value or "\n" in value:
        raise InputError("the key file must hold one line")
    return "CODEX_API_KEY", value


@main_guard
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("start")
    s.add_argument("--author", required=True)
    s.add_argument("--evaluation", required=True, help="evaluation folder name under AUTHOR (quality, review)")
    s.add_argument("--brief", required=True)
    s.add_argument("--engine", choices=["codex", "claude"], default="codex")
    s.add_argument("--model", default=None)
    s.add_argument("--codex-bin", default=shutil.which("codex") or "codex")
    s.add_argument("--codex-key-file", default=None)
    s.add_argument("--prompt-extra", default="")
    s.add_argument("--mask-inside", action="append", default=[],
                   help="a folder under /author/<EVAL>/ hidden from the session by an empty tmpfs (repeatable; e.g. the\n"
                        "ceiling-check runs and graders during the replacement pass)")
    s.add_argument("--max-turns", type=int, default=200)
    s.add_argument("--budget-usd", type=float, default=20.0)
    add_common(s)
    a = ap.parse_args(argv)
    author, brief = Path(a.author).resolve(), Path(a.brief).resolve()
    check_author(author)
    if not brief.is_file():
        raise InputError("brief not found")
    if a.engine == "codex":
        a.claude_bin = a.codex_bin
        if a.credential != "none" and not a.codex_key_file:
            raise InputError("engine codex needs --codex-key-file (or --credential none for tests)")
    check_id(a.evaluation, "evaluation")
    r = resolve(a)
    state_root = author / a.evaluation / "private" / "_author-cli-state"
    state_root.mkdir(parents=True, mode=0o700, exist_ok=True)
    for p in (author / a.evaluation, author / a.evaluation / "private"):
        os.chmod(p, 0o700)
    inside_state = f"/author/{a.evaluation}/private/_author-cli-state"
    masks = [inside_state]
    for m in a.mask_inside:
        parts = Path(m).parts
        if not m.startswith(f"/author/{a.evaluation}/") or ".." in parts or len(parts) < 4:
            raise InputError(f"--mask-inside must name a folder under /author/{a.evaluation}/")
        host = author / Path(*parts[2:])
        if not host.is_dir() or host.is_symlink():
            raise InputError(f"--mask-inside {m}: no such folder in AUTHOR")
        masks.append(m)
    forb, env_forb = default_forbidden(r["wr"], a.protect)
    forb = carve(forb, author)
    env_forb = [x for x in env_forb if not inside(str(author), [x])]
    rid = f"author-{time.strftime('%Y%m%dT%H%M%S')}-{a.engine}"
    dest = state_root / rid
    spec = Spec(bwrap=a.bwrap, cli=r["cli"], interp_prefix=a.interp_prefix, plugin=None, case=None,
                run_dir=new_run_dir(r["work"], dest), extra_ro=[(brief, f"/brief/{brief.name}")],
                extra_rw=[(author, "/author")], forbidden=forb, env_forbidden=env_forb, chdir="/author",
                masks_inside=masks)
    prompt = PROMPT.format(brief=f"/brief/{brief.name}", extra=a.prompt_extra, evaluation=a.evaluation)
    if a.engine == "codex":
        cmd = [spec.cli_inside, "exec", "--skip-git-repo-check", "--dangerously-bypass-approvals-and-sandbox",
               "-C", "/author"] + (["-m", a.model] if a.model else []) + ["-"]
        cred = None if a.credential == "none" else key_from(a.codex_key_file)
    else:
        if not a.model:
            raise InputError("engine claude needs --model")
        cmd = claude_cmd(spec.cli_inside, a.model, a.max_turns, a.budget_usd,
                         ["Read", "Glob", "Grep", "Bash", "Write", "Edit"],
                         ["WebFetch", "WebSearch", "Agent", "Task", "Skill"], False)
        cred = r["credential"]
    try:
        rec = execute(run_id=rid, spec=spec, cmd=cmd, prompt=prompt, dest=dest,
                      credential=cred, python_inside=r["python_inside"], wall_s=a.wall_s, plugin_expected=False,
                      expect_init=a.engine == "claude", meta={"kind": "author", "engine": a.engine,
                                                             "author_mode": "0700"})
    except CredentialBlocked as exc:
        return emit({"status": "blocked", "error": str(exc)}, FAIL)
    return emit({"status": rec["status"], "run": summary(rec)}, OK if rec["status"] == "ok" else FAIL)


if __name__ == "__main__":
    sys.exit(main())

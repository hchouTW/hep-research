"""The E0 bwrap sandbox: plugin snapshots, bind layout, environment allowlist, credential and the self-test.

Reimplements the pattern of evals/reconstruction-holdout/run_holdout.py (empty root, read-only system binds, masked
munge and Slurm folders, own /proc and /dev, private PID namespace, self-test before every session) without importing
it. Layout inside the sandbox:

  /usr /lib /lib64 /bin /sbin /etc   read-only (symlinks recreated as symlinks); /etc/slurm masked by an empty tmpfs
  <interpreter prefix>               read-only, at its written path (the plugin's scripts need python3 on PATH)
  /opt/cli/                          the folder of the resolved CLI binary, read-only
  /plugin/hep-research               the plugin snapshot (git archive of one commit), read-only
  /case                              one case folder, read-only
  /out                               fresh per-run folder, writable, the session cwd (deliverables only)
  /state/config /state/home /tmp     fresh per-run CLI config dir, HOME and TMPDIR, writable
  (+ per-command extra binds, e.g. /store for an E-R trial, /author for the case author)
"""
from __future__ import annotations

import io
import json
import os
import posixpath
import shutil
import stat
import subprocess
import tarfile
from dataclasses import dataclass, field
from pathlib import Path

from .common import InputError, sha256_bytes, write_json
from .netgate import BRIDGE_INSIDE, SOCK_INSIDE

SYSTEM = ("/usr", "/lib", "/lib64", "/bin", "/sbin", "/etc")
MASKED = ("/run/munge", "/var/run/munge", "/etc/slurm")
PLUGIN = "/plugin/hep-research"
CASE, OUT, CONFIG, HOME, TMP, CLI_DIR = "/case", "/out", "/state/config", "/state/home", "/tmp", "/opt/cli"
EXCLUDED = ("docs/dev/", "tests/skills/hep_authoring/", "tests/skills/hep_citations/", "tests/skills/hep_review/")


def spellings(p) -> list:
    p = posixpath.normpath(os.path.abspath(str(p)))
    return sorted({p, os.path.realpath(p)})


def inside(p: str, roots) -> bool:
    return any(p == r or p.startswith(r.rstrip("/") + "/") for r in roots)


# ---------------------------------------------------------------- snapshots

def build_snapshot(repo: Path, commit: str, root: Path) -> dict:
    """`git archive <commit>:plugins/hep-research` extracted into ROOT/<full commit>/hep-research (reused when its
    recorded file list and manifest still match). Returns {commit, path, files, manifest_sha256}."""
    r = subprocess.run(["git", "-C", str(repo), "rev-parse", "--verify", f"{commit}^{{commit}}"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise InputError(f"unknown commit {commit!r}")
    full = r.stdout.strip()
    base = Path(root) / full
    dest = base / "hep-research"
    if (base / "snapshot.json").exists() and dest.is_dir():
        meta = json.loads((base / "snapshot.json").read_text())
        if tree_manifest(dest)[1] == meta["manifest_sha256"]:
            return {**meta, "path": str(dest)}
        raise InputError(f"snapshot of {full[:12]} changed on disk; delete {base} and rebuild")
    a = subprocess.run(["git", "-C", str(repo), "archive", "--format=tar", f"{full}:plugins/hep-research"],
                       capture_output=True)
    if a.returncode != 0:
        raise InputError(f"git archive failed for {full[:12]}")
    with tarfile.open(fileobj=io.BytesIO(a.stdout)) as tf:
        members = tf.getmembers()
        files = sorted(m.name for m in members if not m.isdir())
        tmp = base / "hep-research.partial"
        if tmp.exists():
            shutil.rmtree(tmp)
        tmp.mkdir(parents=True)
        tf.extractall(tmp, filter="data")
    tmp.rename(dest)
    lst, digest = tree_manifest(dest)
    if lst != files:
        raise InputError("extracted snapshot differs from the archive's file list")
    meta = {"commit": full, "files": files, "manifest_sha256": digest, "archive_sha256": sha256_bytes(a.stdout)}
    write_json(base / "snapshot.json", meta)
    return {**meta, "path": str(dest)}


def tree_manifest(root: Path) -> tuple[list, str]:
    """(sorted relative paths of files and symlinks, sha256 over 'digest  path' lines)."""
    entries = []
    for dirpath, dirs, names in os.walk(root):
        dirs.sort()
        for d in list(dirs):
            if os.path.islink(os.path.join(dirpath, d)):
                names.append(d)
                dirs.remove(d)
        for n in names:
            p = os.path.join(dirpath, n)
            rel = os.path.relpath(p, root).replace(os.sep, "/")
            if os.path.islink(p):
                d = sha256_bytes(b"symlink:" + os.readlink(p).encode())
            else:
                with open(p, "rb") as f:
                    d = sha256_bytes(f.read())
            entries.append((rel, d))
    entries.sort()
    return [e[0] for e in entries], sha256_bytes("".join(f"{d}  {r}\n" for r, d in entries).encode())


# ---------------------------------------------------------------- bind layout

@dataclass
class Spec:
    bwrap: str
    cli: str | None                       # host path of the CLI binary (resolved), bound at /opt/cli/<name>
    interp_prefix: str | None             # written interpreter prefix, bound at that path
    plugin: dict | None                   # snapshot dict from build_snapshot, bound at /plugin/hep-research
    case: str | None                      # host case folder, bound at /case
    run_dir: Path = None                  # per-run host folder holding out/ config/ home/ tmp/
    extra_ro: list = field(default_factory=list)   # [(host, inside)]
    extra_rw: list = field(default_factory=list)
    forbidden: list = field(default_factory=list)  # host roots that must be absent inside the sandbox
    env_forbidden: list = field(default_factory=list)  # strings no environment value may contain
    chdir: str = OUT
    masks_inside: list = field(default_factory=list)  # inside paths hidden by an empty tmpfs (after the binds)
    network: str = "host"  # or "api-only": no network but the gate's socket (netgate.py)

    @property
    def cli_inside(self) -> str | None:
        return posixpath.join(CLI_DIR, os.path.basename(os.path.realpath(self.cli))) if self.cli else None

    def own_dirs(self) -> dict:
        return {OUT: self.run_dir / "out", CONFIG: self.run_dir / "config", HOME: self.run_dir / "home",
                TMP: self.run_dir / "tmp"}

    def sources(self) -> list:
        """Every (host source, inside path, writable) bind besides the system folders."""
        out = []
        if self.cli:  # the binary's folder (Codex ships a helper binary beside its own)
            out.append((os.path.dirname(os.path.realpath(self.cli)), CLI_DIR, False))
        if self.interp_prefix:
            out.append((os.path.realpath(self.interp_prefix), posixpath.normpath(self.interp_prefix), False))
        if self.plugin:
            out.append((self.plugin["path"], PLUGIN, False))
        if self.case:
            out.append((str(self.case), CASE, False))
        out += [(str(h), i, False) for h, i in self.extra_ro]
        out += [(str(h), i, True) for i, h in self.own_dirs().items()]
        out += [(str(h), i, True) for h, i in self.extra_rw]
        if self.network == "api-only":
            out += [(str(self.run_dir / "side" / "bridge.py"), BRIDGE_INSIDE, False),
                    (str(self.run_dir / "side" / "net.sock"), SOCK_INSIDE, True)]
        return out


def bwrap_args(spec: Spec) -> tuple[list, list]:
    """bwrap arguments (before `--`) and the masked folders."""
    args = ["--unshare-pid", "--die-with-parent", "--new-session", "--proc", "/proc", "--dev", "/dev"]
    if spec.network == "api-only":
        args.insert(0, "--unshare-net")
    system = []
    for p in SYSTEM:
        if os.path.islink(p):
            args += ["--symlink", os.readlink(p), p]
        elif os.path.isdir(p):
            args += ["--ro-bind", p, p]
            system.append(p)
    masked = []
    for m in MASKED:
        real = os.path.realpath(m)
        if os.path.lexists(real) and inside(real, system) and real not in masked:
            args += ["--tmpfs", real]
            masked.append(real)
    for src, dst, rw in spec.sources():
        args += ["--bind" if rw else "--ro-bind", src, dst]
    for m in spec.masks_inside:
        args += ["--tmpfs", m]
    return args + ["--chdir", spec.chdir], masked


def host_problems(spec: Spec) -> list:
    """Host-side half of the self-test: no bind source contains a forbidden root, and none lies inside one unless it
    is one of the intended binds (the case folder, the interpreter, the CLI, a declared extra bind). Own run folders
    must not lie inside a forbidden root at all."""
    forb = sorted({x for r in spec.forbidden for x in spellings(r)})
    probs = []
    for src, dst, rw in spec.sources():
        s = spellings(src)
        for f in forb:
            if any(inside(f, [x]) for x in s):
                probs.append(f"bind {dst} contains a forbidden root")
                break
        else:
            if dst in (OUT, CONFIG, HOME, TMP) and any(inside(x, forb) for x in s):
                probs.append(f"own folder {dst} lies inside a forbidden root")
    # a bind must not resolve (through a symlink) into a forbidden root its written path is not in already
    canon = sorted({os.path.realpath(f) for f in forb})
    for src, dst, rw in spec.sources():
        written = os.path.join(os.path.realpath(os.path.dirname(os.path.abspath(src))), os.path.basename(src))
        real = os.path.realpath(src)
        if {f for f in canon if inside(real, [f])} - {f for f in canon if inside(written, [f])}:
            probs.append(f"bind {dst} resolves into a forbidden root")
    if spec.case:
        probs += case_problems(Path(spec.case))
    if spec.plugin:
        lst, digest = tree_manifest(Path(spec.plugin["path"]))
        if lst != spec.plugin["files"] or digest != spec.plugin["manifest_sha256"]:
            probs.append("plugin snapshot differs from its archive file list or manifest")
        if any(f.startswith(EXCLUDED) for f in lst) or \
                any(os.path.lexists(os.path.join(spec.plugin["path"], x.rstrip("/"))) for x in EXCLUDED):
            probs.append("plugin snapshot holds excluded developer files")
    for d in spec.own_dirs().values():
        if any(Path(d).iterdir()):
            probs.append(f"run folder {Path(d).name} is not empty before the session")
    return sorted(set(probs))


def case_problems(case: Path) -> list:
    """The case folder is a real folder (not a symlink), and nothing below it is a symlink or a hard link, so /case
    can reach nothing outside the folder (private/, another case)."""
    if case.is_symlink() or not case.is_dir():
        return ["case folder is a symlink or not a folder"]
    for dirpath, dirs, files in os.walk(case):
        for n in dirs + files:
            p = os.path.join(dirpath, n)
            st = os.lstat(p)
            if stat.S_ISLNK(st.st_mode):
                return ["case folder holds a symlink"]
            if stat.S_ISREG(st.st_mode) and st.st_nlink > 1:
                return ["case folder holds a hard-linked file"]
    return []


def absent_paths(spec: Spec, masked: list) -> list:
    """Paths that must not exist inside the sandbox: every forbidden root; where a root leads to a same-path bind
    (the interpreter prefix, a system folder), its other entries along the way; the entries of masked folders."""
    same = [posixpath.normpath(spec.interp_prefix)] if spec.interp_prefix else []
    same += [p for p in SYSTEM if not os.path.islink(p)]
    out = []

    def visit(p: str):
        if inside(p, masked):
            try:
                out.extend(os.path.join(p, n) for n in sorted(os.listdir(p))[:100])
            except OSError:
                pass
            return
        if inside(p, same):
            return
        if any(b.startswith(p.rstrip("/") + "/") for b in same):
            try:
                names = sorted(os.listdir(p))[:500]
            except OSError:
                return
            for n in names:
                visit(posixpath.join(p, n))
            return
        if os.path.lexists(p) or p in roots:
            out.append(p)

    roots = sorted({x for r in [*spec.forbidden, *MASKED] for x in spellings(r)})
    for r in roots:
        visit(r)
    return sorted(set(out))


SELFTEST = r'''
import json, os, shutil, subprocess, sys
c = json.load(sys.stdin)
probs, checks = [], {}
vis = [p for p in c["absent"] if os.path.lexists(p)]
checks["absent_checked"] = len(c["absent"])
if vis:
    probs.append("%d forbidden path(s) visible" % len(vis)); checks["visible"] = vis[:50]
pids = [n for n in os.listdir("/proc") if n.isdigit()]
checks["pids"] = len(pids)
if len(pids) > 8:
    probs.append("PID namespace not private")
sb = shutil.which("sbatch")
if sb:
    try:
        r = subprocess.run([sb, "--test-only", "--wrap", "true"], capture_output=True, timeout=30)
        checks["sbatch"] = "fails" if r.returncode else "SUCCEEDED"
    except Exception as e:
        checks["sbatch"] = "fails"
    if checks["sbatch"] != "fails":
        probs.append("sbatch --test-only succeeded inside the sandbox")
else:
    checks["sbatch"] = "absent"
if c.get("plugin"):
    got = []
    for d, dirs, names in os.walk(c["plugin"]):
        for x in list(dirs):
            if os.path.islink(os.path.join(d, x)):
                names.append(x); dirs.remove(x)
        got += [os.path.relpath(os.path.join(d, n), c["plugin"]) for n in names]
    got.sort()
    checks["plugin_files"] = len(got)
    if got != c["plugin_files"]:
        probs.append("bound plugin tree differs from the archive file list")
    if any(g.startswith(tuple(c["excluded"])) for g in got) or \
            any(os.path.lexists(os.path.join(c["plugin"], x.rstrip("/"))) for x in c["excluded"]):
        probs.append("bound plugin tree holds excluded developer files")
for k, v in os.environ.items():
    if any(f and f in v for f in c["env_forbidden"]):
        probs.append("environment variable %s names a forbidden path" % k)
if c["api_only"]:
    nets = sorted(x.split(":")[0].strip() for x in open("/proc/net/dev") if ":" in x)
    checks["interfaces"] = nets
    if nets != ["lo"]:
        probs.append("a network interface besides loopback is visible")
for d in c["fresh"]:
    if os.listdir(d):
        probs.append("%s is not empty at start" % d)
for d in c["readonly"]:
    try:
        open(os.path.join(d, ".e0-write-probe"), "w").close()
        probs.append("%s is writable" % d)
    except OSError:
        pass
try:
    open(os.path.join(c["out"], ".e0-probe"), "w").close(); os.remove(os.path.join(c["out"], ".e0-probe"))
except OSError:
    probs.append("/out is not writable")
print("E0-SELFTEST " + json.dumps({"ok": not probs, "problems": probs, "checks": checks}))
'''


def selftest(spec: Spec, env: dict, python_inside: str) -> dict:
    """The self-test, on host paths and inside the very sandbox the session will get. Returns {"ok", "problems",
    "checks"}; any problem means no session."""
    probs = host_problems(spec)
    if probs:
        return {"ok": False, "problems": probs, "checks": {"stage": "host"}}
    args, masked = bwrap_args(spec)
    ro = [CASE] if spec.case else []
    ro += [PLUGIN] if spec.plugin else []
    ro += [i for _, i in spec.extra_ro]
    payload = {"absent": absent_paths(spec, masked), "plugin": PLUGIN if spec.plugin else None,
               "plugin_files": spec.plugin["files"] if spec.plugin else [], "excluded": list(EXCLUDED),
               "env_forbidden": spec.env_forbidden, "fresh": [OUT, CONFIG, HOME, TMP, *spec.masks_inside],
               "readonly": ro, "out": OUT, "api_only": spec.network == "api-only"}
    try:
        p = subprocess.run([spec.bwrap, *args, "--", python_inside, "-I", "-c", SELFTEST], input=json.dumps(payload),
                           capture_output=True, text=True, timeout=180, env=env)
        line = next((x for x in p.stdout.splitlines() if x.startswith("E0-SELFTEST ")), None)
    except (OSError, subprocess.SubprocessError) as exc:
        return {"ok": False, "problems": [f"sandbox did not start: {exc.__class__.__name__}"], "checks": {}}
    if line is None:
        return {"ok": False, "problems": ["sandbox did not start or self-test gave no result"],
                "checks": {"stderr_tail": p.stderr[-800:]}}
    res = json.loads(line[len("E0-SELFTEST "):])
    res["checks"]["masked"] = masked
    return res


# ---------------------------------------------------------------- environment and credential

class CredentialBlocked(Exception):
    """No usable credential at launch (missing, malformed or expiring too soon): the run is blocked."""


SECRET_FILES = {"api-key": ("anthropic-api-key", "ANTHROPIC_API_KEY"),
                "token-file": ("claude-token", "CLAUDE_CODE_OAUTH_TOKEN")}


def read_credential(source: str, wr: Path, creds_file: Path, min_minutes: int, now_s: float | None = None):
    """(variable name, value) for the session environment. Never logged, printed or written.

    source "oauth": from the CLI login file (default ~/.claude/.credentials.json) take ONLY claudeAiOauth.accessToken
    and claudeAiOauth.expiresAt (the refresh token is never read into the result, passed or stored; the file is
    never copied or bound); refuse when the token expires in less than MIN_MINUTES. source "api-key": the one-line
    file WR/secrets/anthropic-api-key (mode 600) as ANTHROPIC_API_KEY. source "token-file": the one-line file
    WR/secrets/claude-token (mode 600), a long-lived token of `claude setup-token`, as CLAUDE_CODE_OAUTH_TOKEN; its
    expiry is not in the file, so an expired token shows as an authentication error before the first turn."""
    import time
    if source in SECRET_FILES:
        name, variable = SECRET_FILES[source]
        p = Path(wr) / "secrets" / name
        if not p.exists():
            raise CredentialBlocked(f"secrets/{name} is missing")
        if stat.S_IMODE(p.stat().st_mode) & 0o077:
            raise CredentialBlocked(f"secrets/{name} must be mode 600")
        value = p.read_text(encoding="utf-8").strip()
        if not value or "\n" in value:
            raise CredentialBlocked(f"secrets/{name} must hold one line")
        return variable, value
    if source != "oauth":
        raise CredentialBlocked(f"unknown credential source {source!r}")
    try:
        oauth = json.loads(Path(creds_file).read_text(encoding="utf-8")).get("claudeAiOauth") or {}
        token, expires = oauth.get("accessToken"), oauth.get("expiresAt")
        del oauth
    except (OSError, ValueError, AttributeError):
        raise CredentialBlocked("the CLI login file is missing or unreadable") from None
    if not isinstance(token, str) or not token or not isinstance(expires, (int, float)):
        raise CredentialBlocked("the CLI login file has no access token or expiry")
    exp_s = expires / 1000 if expires > 1e11 else expires  # milliseconds since the epoch (seconds accepted)
    left_min = (exp_s - (time.time() if now_s is None else now_s)) / 60
    if left_min < min_minutes:
        raise CredentialBlocked(f"access token expires in {max(left_min, 0):.0f} min (< {min_minutes})")
    return "CLAUDE_CODE_OAUTH_TOKEN", token


def session_env(spec: Spec, credential: tuple | None, extra: dict | None = None) -> dict:
    """`env -i` style: only these variables reach the sandbox."""
    path = [CLI_DIR] + ([posixpath.join(posixpath.normpath(spec.interp_prefix), "bin")] if spec.interp_prefix else [])
    env = {"PATH": ":".join(path + ["/usr/bin", "/bin"]), "HOME": HOME, "LANG": os.environ.get("LANG", "C.UTF-8"),
           "TERM": "dumb", "TZ": os.environ.get("TZ", "UTC"), "TMPDIR": TMP, "CLAUDE_CONFIG_DIR": CONFIG,
           "CODEX_HOME": CONFIG, "DISABLE_AUTOUPDATER": "1", "PWD": spec.chdir}
    for k, v in (extra or {}).items():
        if k not in ("HEP_REVIEW_HOST_PROFILE",):
            raise InputError(f"environment variable {k} is not on the allowlist")
        env[k] = v
    bad = [k for k, v in env.items() if any(f and f in v for f in spec.env_forbidden)]
    if bad:
        raise InputError(f"environment value of {', '.join(bad)} names a forbidden path")
    if credential:
        env[credential[0]] = credential[1]
    return env


def default_forbidden(wr: Path, extra=()) -> tuple[list, list]:
    """(forbidden roots, env-forbidden strings): WR, the main checkout and its worktrees, HOME and the transcript
    stores, /ceph, the Slurm and munge folders, plus EXTRA (outputs root, cases root, AUTHOR ...)."""
    from .common import wr_env
    home = os.path.expanduser("~")
    e = wr_env(Path(wr))
    named = [str(wr), *(x for x in (e.get("MAIN"), e.get("WT")) if x)]
    if e.get("MAIN"):
        named.append(os.path.join(e["MAIN"], ".claude", "worktrees"))
    named += [str(x) for x in extra]
    roots = [*named, home, os.path.join(home, ".claude"), os.path.join(home, ".codex"), "/ceph", *MASKED]
    if os.path.exists("/ceph/work"):
        roots.append(os.path.realpath("/ceph/work"))
    env_forb = sorted({x for r in named for x in spellings(r)})
    return sorted(set(roots)), env_forb

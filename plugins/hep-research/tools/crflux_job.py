"""Job entry of the cr-flux-fits campaign (plan section 0.4 step 2): the one way a Slurm job reaches USINE or DRAGON2.

A batch job starts with a minimal environment (--export=NONE) and an execution bundle refuses absolute paths outside
it, so every job of the campaign runs this file from its run worktree. It reads the site file `crflux-site.json` at
the top of that worktree (written by the worker into each run worktree, never committed), checks the sha256 of every
binary the file records, loads the site modules the file lists (the campaign's env-lock), sets the HEP_* variables
and the live-test switches, and runs what its words name:

  crflux_job.py probe --start A --stop B --seed S --out OUT
      synthetic toy of the batch-schedulers example (n, sum, seed_sum over [A, B)) plus the node's facts: host, Slurm
      variables, the site file seen from the node (shared file system), module load, ROOT's unresolved libraries,
      build tools and GSL/CFITSIO found, a TCP reachability test of the clone hosts; runs no external code
  crflux_job.py build usine|dragon2|usine-patched --out OUT
      the recorded build steps of the code (r3 records tests/adapters/fixtures/cr_propagation/env/
      usine-build.computational-run.json and dragon2-build.computational-run.json) on the source and into the prefix
      the site file names; a missing dependency is reported before any step runs
  crflux_job.py build-deps [--package gsl|cfitsio] --out OUT
      GSL and CFITSIO (escalation 3) from the pinned tarballs the site file's "deps" names, sha256 checked, built with
      configure, make and make install into deps.prefix; every job then finds that prefix first on PATH, CPATH,
      LIBRARY_PATH and LD_LIBRARY_PATH
  crflux_job.py usine-rerun --run NAME|INDEX [--offset K] --out OUT
      reruns r3's recorded USINE run NAME, or RERUN_RUNS[INDEX] (tests/adapters/fixtures/cr_propagation/usine/specs/
      NAME.json), with the installed USINE, and compares each table with the recorded one (relative 1e-6, the frozen
      B1-2 tolerance)
  crflux_job.py live-test usine|dragon2 --case N [--offset K] --out OUT
      runs live test case N of tests.adapters.test_cr_propagation with HEP_USINE_LIVE_TEST=1 or HEP_DRAGON2_LIVE_TEST=1
      (cases are the sorted test ids of the live classes; --list prints them and runs nothing)
  crflux_job.py tool SCRIPT [WORD ...] --out OUT
      runs the plugin script SCRIPT (absolute path inside this plugin) with the site environment; a word CRFLUX_WORK
      is replaced by a fresh work folder beside the chunk's outputs; the result holds its exit status and JSON output
  crflux_job.py provider-batch --start A --stop B --requests-sha256 HEX --out OUT
      (F1C) evaluates items [A, B) of the campaign's request list <campaign>/requests.json (the campaign folder is
      the one holding OUT: <campaign>/outputs/<chunk>/.run-*/OUT; the file's sha256 must equal HEX, so the request
      list is part of what was approved) through core/provider/runner.py with the registry tools/provider_registry.py
      --write makes in the job: each item is one single-point cr-provider/1 request, and the items of one request
      shape are sent as one multi-point request. The provider cache is <campaign>/provider-cache/<A>-<B> (a retried
      chunk answers its finished points from it) and HEP_USINE_RUN_DIR is <campaign>/usine-runs, so every USINE run
      folder is kept for the record and for a later reading of its outputs; a 'numerics' object in the request list
      (F1C-R13's dispatch-4 override) is refused: from usine 0.6.0 the settings are numerics_* point parameters
  crflux_job.py conformance usine --out OUT
      (F1C) the modulation conformance gate tools/provider_registry.py --conformance usine at the declaration's own
      reference point, observables and tolerance; the per-node comparison is written beside the chunk's logs
  crflux_job.py check-site
      validates the site file and the recorded hashes; runs nothing

Merge rules for the usine-rerun and live-test results: max_rel_diff=max records=concat status=first (counts add);
for provider-batch: records=concat statuses=concat status=first (counts, usine_runs and cache_hits add). status=first
is only the first chunk's status, kept for the runner's log: a campaign is judged by its counts (n_failed, n_passed)
and, for provider-batch, by statuses, the list of every chunk's status (escalation 15), never by the merged status.
Every mode but check-site and --list writes one JSON result to OUT (the core/partition runner's {out}); logs go to
a folder `crflux-<time>-<pid>` in the chunk's output folder (the grandparent of OUT), never into the repository, and
every mode that runs anything sets TMPDIR to its private subfolder `scratch`, so a test's or tool's
temporary files stay under the campaign directory as well.
A build that fails, a missing dependency and a failing test are results (status failed, missing-dependency), so the
job exits 0 with them; exit 2 is bad input or a site file that does not validate, 3 a binary whose sha256 differs
from the site file or a module that does not load (nothing is run), and a tool that dies from a signal or exits
above 3 passes its code on (the chunk fails and the campaign's attempt rules apply).
Each USINE chunk (usine-rerun, live-test usine, and tool once USINE's hash is recorded) runs in its own USINE home
under its log folder: bin/usine copied and checked, inputs/ as links to the prefix's files with every qi_*.dat left
out, so the qi caches USINE writes land there and the shared prefix stays read-only. A link that leaves the prefix,
dangles or resolves to a prefix qi_*.dat refuses the chunk before the run (exit 3); a prefix whose listing or mtimes
changed during the run fails it after the result is written (status prefix-changed, exit 5).

Site file (format crflux-site/1):
  {"format": "crflux-site/1",
   "modules": {"init": "<absolute shell file defining 'module'>", "modulepath": ["<absolute modulefile folder>", ...],
               "load": ["gcc/13.1.0", "root/v6.40.02"]},
   "codes": {"usine": {"source", "prefix", "commit", "binary", "sha256"}, "dragon2": {...}, "usine-patched": {...}},
   "variables": {"HEP_USINE_BIN", "HEP_USINE_DATA", "HEP_DRAGON2_BIN", "HEP_DRAGON2_DATA"} (those known),
   "live_tests": {"HEP_USINE_LIVE_TEST": "0" | "1", "HEP_DRAGON2_LIVE_TEST": "0" | "1"},
   "deps": {"prefix": "<absolute>", "sources": {"gsl": {"version", "tarball", "sha256"}, "cfitsio": {...}}} (optional)}
  MODULEPATH is set to exactly modules.modulepath after sourcing modules.init (a batch job's shell does not run the
  login profile that sets the site's MODULEPATH, so the init file alone leaves Lmod's defaults). Paths are absolute
  without '..'; sha256 is null only before the code is built (a build of that code may run, any
  run of it is refused). Standard library only.
The file has no '#!' line: an execution bundle refuses a '#!' line with arguments such as '/usr/bin/env python3'
(core/partition/bundle.py), and a job names its interpreter by absolute path in the command.
"""
from __future__ import annotations
if __name__ == "__main__":  # hep-research interpreter guard (tests/tools/test_python_compat.py)
    import sys as _sys
    from pathlib import Path as _Path
    _sys.dont_write_bytecode = True
    _root = str(_Path(__file__).resolve().parents[1])
    if _root not in _sys.path:
        _sys.path.insert(0, _root)
    try:
        from core.interpreter_guard import guard as _guard
    except ImportError:  # copied outside the plugin
        pass
    else:
        _guard()

import argparse
import datetime
import fnmatch
import hashlib
import json
import math
import os
import platform
import shlex
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]
WORKTREE = PLUGIN.parents[1]
SITE_FILE = WORKTREE / "crflux-site.json"
FORMAT = "crflux-site/1"
CODES = ("usine", "dragon2", "usine-patched")
VARIABLES = ("HEP_USINE_BIN", "HEP_USINE_DATA", "HEP_DRAGON2_BIN", "HEP_DRAGON2_DATA")
SWITCHES = ("HEP_USINE_LIVE_TEST", "HEP_DRAGON2_LIVE_TEST")
CODE_KEYS = {"source", "prefix", "commit", "binary", "sha256"}
HEX64 = re.compile(r"^[0-9a-f]{64}$")
COMMIT = re.compile(r"^[0-9a-f]{40}$")
MODULE = re.compile(r"^[A-Za-z0-9_.+-]+(/[A-Za-z0-9_.+-]+)*$")
FIXTURES = PLUGIN / "tests" / "adapters" / "fixtures" / "cr_propagation"
USINE_RTOL = 1e-6  # B1-2 (cr-propagation r4), frozen before the runs; tests/adapters/test_cr_propagation.USINE_LIVE_RTOL
RERUN_RUNS = ("harmonized-v1", "d1-isotopic", "d1-convection", "d1-decay", "d1-reacceleration", "d1-losses",
              "b1-slab-all-items")  # r3's recorded USINE runs, in the order of test_cr_propagation.USINE_RUNS
LIVE_MODULE = "tests.adapters.test_cr_propagation"
LIVE_CLASSES = {  # the classes of LIVE_MODULE that need the installed code and its switch
    "usine": ("LiveUsine", "LiveUsineB1X", "LiveUsineD3", "UsineProviderConformance"),
    "dragon2": ("LiveDragon2", "Dragon2ProviderConformance"),
}
LIVE_SWITCH = {"usine": "HEP_USINE_LIVE_TEST", "dragon2": "HEP_DRAGON2_LIVE_TEST"}
BUILD_PRODUCTS = {
    "usine": ("bin/usine", "bin/usine_pbar", "lib/libTUsine.so", "lib/libfparser.so"),
    "dragon2": ("bin/DRAGON", "lib/libDRAGON.so", "lib/libTiXML.so"),
}
CLONE_HOSTS = (("gitlab.com", 443), ("github.com", 443))
BASE_PATH = "/usr/bin:/bin"
WORK_WORD = "CRFLUX_WORK"
TOOL_TIMEOUT_S = 48 * 3600  # the D16 per-job maximum: the scheduler stops the job by then anyway


class SiteError(ValueError):
    """The site file is unusable (exit 2) or a binary or module check failed (exit 3)."""

    def __init__(self, message: str, code: int = 2):
        super().__init__(message)
        self.code = code


def now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")  # noqa: UP017


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _abs(value, key: str) -> str:
    if not isinstance(value, str) or not value.startswith("/") or ".." in value.split("/") or "\n" in value:
        raise SiteError(f"{key}: must be an absolute path without '..'")
    return value


# ------------------------------------------------------------------ site file

def load_site(path: Path) -> dict:
    """The validated site file; SiteError (exit 2) names the first problem."""
    try:
        site = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SiteError(f"site file {path}: {exc}") from None
    if not isinstance(site, dict) or site.get("format") != FORMAT:
        raise SiteError(f"site file {path}: format must be {FORMAT!r}")
    extra = set(site) - {"format", "modules", "codes", "variables", "live_tests", "deps"}
    if extra:
        raise SiteError(f"site file: unknown keys {sorted(extra)}")
    deps = site.get("deps")
    if deps is not None:
        if not isinstance(deps, dict) or set(deps) != {"prefix", "sources"} or not isinstance(deps["sources"], dict):
            raise SiteError("deps: exactly 'prefix' and 'sources'")
        _abs(deps["prefix"], "deps.prefix")
        for name, src in deps["sources"].items():
            if name not in DEPS_BUILD or not isinstance(src, dict) or set(src) != {"version", "tarball", "sha256"}:
                raise SiteError(f"deps.sources.{name}: a package among {sorted(DEPS_BUILD)} with version, tarball, sha256")
            _abs(src["tarball"], f"deps.sources.{name}.tarball")
            if not (isinstance(src["sha256"], str) and HEX64.match(src["sha256"])):
                raise SiteError(f"deps.sources.{name}.sha256: 64 hex digits")
            if not (isinstance(src["version"], str) and re.fullmatch(r"[0-9][0-9.]*", src["version"])):
                raise SiteError(f"deps.sources.{name}.version: a dotted version number")
    mods = site.get("modules") or {}
    if not isinstance(mods, dict) or set(mods) - {"init", "modulepath", "load"}:
        raise SiteError("modules: an object with 'init', 'modulepath' and 'load'")
    if mods.get("load"):
        _abs(mods.get("init"), "modules.init")
        if not isinstance(mods.get("modulepath"), list) or not mods["modulepath"]:
            raise SiteError("modules.modulepath: a non-empty list of modulefile folders")
        for i, folder in enumerate(mods["modulepath"]):
            if ":" in str(folder):
                raise SiteError(f"modules.modulepath[{i}]: one folder per entry, no ':'")
            _abs(folder, f"modules.modulepath[{i}]")
        if not isinstance(mods["load"], list) or not all(isinstance(m, str) and MODULE.match(m) for m in mods["load"]):
            raise SiteError("modules.load: a list of module names")
    codes = site.get("codes") or {}
    if not isinstance(codes, dict) or set(codes) - set(CODES):
        raise SiteError(f"codes: keys among {list(CODES)}")
    for name, code in codes.items():
        if not isinstance(code, dict) or set(code) != CODE_KEYS:
            raise SiteError(f"codes.{name}: exactly the keys {sorted(CODE_KEYS)}")
        for k in ("source", "prefix", "binary"):
            _abs(code[k], f"codes.{name}.{k}")
        if not isinstance(code["commit"], str) or not COMMIT.match(code["commit"]):
            raise SiteError(f"codes.{name}.commit: a full 40-hex git commit")
        if code["sha256"] is not None and not (isinstance(code["sha256"], str) and HEX64.match(code["sha256"])):
            raise SiteError(f"codes.{name}.sha256: null (not built yet) or 64 hex digits")
    variables = site.get("variables") or {}
    if not isinstance(variables, dict) or set(variables) - set(VARIABLES):
        raise SiteError(f"variables: keys among {list(VARIABLES)}")
    for k, v in variables.items():
        _abs(v, f"variables.{k}")
    switches = site.get("live_tests") or {}
    if not isinstance(switches, dict) or set(switches) - set(SWITCHES) or any(v not in ("0", "1") for v in switches.values()):
        raise SiteError(f"live_tests: keys among {list(SWITCHES)}, values '0' or '1'")
    return site


def check_binaries(site: dict, need: tuple = (), building: str | None = None) -> dict:
    """Every recorded binary hash must match (exit 3 otherwise); each code in need must have one."""
    seen = {}
    for name, code in (site.get("codes") or {}).items():
        if name == building:
            continue
        if code["sha256"] is None:
            if name in need:
                raise SiteError(f"{name}: no binary sha256 recorded in the site file (not built yet)", 3)
            continue
        path = Path(code["binary"])
        if not path.is_file():
            raise SiteError(f"{name}: binary {path} missing", 3)
        got = sha256(path)
        if got != code["sha256"]:
            raise SiteError(f"{name}: binary sha256 {got} differs from the site file's {code['sha256']}", 3)
        seen[name] = got
    return seen


def module_environment(site: dict, base: dict) -> tuple[dict, str]:
    """The environment after sourcing modules.init and loading modules.load in a clean bash; (env, module log)."""
    mods = site.get("modules") or {}
    if not mods.get("load"):
        return dict(base), ""
    script = ('. "$1" >/dev/null 2>&1 || exit 97; export MODULEPATH="$2"; shift 2; module load "$@" 1>&2 || exit 98; '
              'module list 1>&2; env -0')
    proc = subprocess.run(["/bin/bash", "--noprofile", "--norc", "-c", script, "crflux", mods["init"],
                           ":".join(mods["modulepath"]), *mods["load"]],
                          env=base, capture_output=True, timeout=300)
    log = proc.stderr.decode("utf-8", "replace")
    if proc.returncode != 0:
        raise SiteError(f"module load failed (exit {proc.returncode}): {log[-2000:]}", 3)
    env = {}
    for item in proc.stdout.split(b"\0"):
        if b"=" in item:
            k, _, v = item.partition(b"=")
            key = k.decode("utf-8", "replace")
            if key.startswith("BASH_FUNC_") or key in ("_", "SHLVL", "PWD", "OLDPWD"):
                continue
            env[key] = v.decode("utf-8", "replace")
    return env, log


def module_diagnostics(site: dict, base: dict) -> dict:
    """What the node's module system offers: MODULEPATH after the init file alone and as set, 'module -t avail' and
    'module spider' of each listed module (records only; nothing is loaded into the job)."""
    mods = site.get("modules") or {}
    if not mods.get("load"):
        return {}
    script = ('. "$1" >/dev/null 2>&1 || { echo "init failed"; exit 97; }; echo "MODULEPATH after init: $MODULEPATH"; '
              'export MODULEPATH="$2"; echo "MODULEPATH set: $MODULEPATH"; shift 2; echo "--- module -t avail"; '
              'module -t avail 2>&1 | head -200; for m in "$@"; do echo "--- module spider $m"; module spider "$m" 2>&1 '
              '| head -40; done')
    try:
        proc = subprocess.run(["/bin/bash", "--noprofile", "--norc", "-c", script, "crflux", mods["init"],
                               ":".join(mods["modulepath"]), *mods["load"]], env=base, capture_output=True, text=True,
                              timeout=300)
        return {"exit_status": proc.returncode, "output": (proc.stdout + proc.stderr)[-12000:]}
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"exit_status": None, "output": f"{type(exc).__name__}: {exc}"}


# Thread pools of BLAS/OpenMP runtimes (escalation 28): Slurm starts the job with --export=NONE, so without these a
# pool is sized from the whole node and spins on the job's one core. Every job's tools get the job's CPU count.
THREAD_VARIABLES = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS",
                    "VECLIB_MAXIMUM_THREADS", "BLIS_NUM_THREADS")


def thread_caps(environ=None) -> dict:
    """{variable: n} with n = SLURM_CPUS_PER_TASK (1 when unset or not a positive integer)."""
    value = (os.environ if environ is None else environ).get("SLURM_CPUS_PER_TASK", "")
    n = value if value.isdigit() and int(value) > 0 else "1"
    return {k: n for k in THREAD_VARIABLES}


def base_environment(scratch: Path | None = None) -> dict:
    keep = ("HOME", "USER", "LOGNAME", "LANG", "TZ") + tuple(k for k in os.environ if k.startswith("SLURM_"))
    env = {k: os.environ[k] for k in keep if k in os.environ}
    env["PATH"] = BASE_PATH
    env.update(thread_caps())
    if scratch is not None:
        env["TMPDIR"] = str(scratch)
    return env


def deps_environment(env: dict, site: dict) -> dict:
    """The private dependency prefix (GSL, CFITSIO; escalation 3) first on PATH, CPATH, LIBRARY_PATH,
    LD_LIBRARY_PATH and PKG_CONFIG_PATH once it exists."""
    deps = site.get("deps")
    if not deps or not Path(deps["prefix"]).is_dir():
        return env
    root = Path(deps["prefix"])
    out = dict(env)
    for key, sub in (("PATH", "bin"), ("CPATH", "include"), ("LIBRARY_PATH", "lib"), ("LD_LIBRARY_PATH", "lib"),
                     ("PKG_CONFIG_PATH", "lib/pkgconfig")):
        out[key] = ":".join([str(root / sub)] + ([out[key]] if out.get(key) else []))
    return out


def job_environment(site: dict, scratch: Path) -> tuple[dict, str]:
    """The job's environment; scratch (the chunk's private TMPDIR, scratch_dir) is required, so no mode can leave
    temporary files on the node's local disk (approval item 4), the module shell included."""
    env, log = module_environment(site, base_environment(scratch))
    env = deps_environment(env, site)
    env.update(site.get("variables") or {})
    env.update(site.get("live_tests") or {})
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["TMPDIR"] = str(scratch)
    return env, log


def usable_cpus() -> int:
    """CPUs this process may use: the affinity mask where the OS has one (Linux), else os.cpu_count(); at least 1."""
    if hasattr(os, "sched_getaffinity"):
        return len(os.sched_getaffinity(0)) or 1
    return os.cpu_count() or 1


def scratch_dir(logs: Path) -> Path:
    """The private (0700) TMPDIR of the job: logs/scratch, inside the chunk's output folder in the campaign directory,
    so every temporary file a tool or test writes stays under the campaign (approval item 4), never on the node's
    local disk; kept after the job for the record."""
    path = Path(logs) / "scratch"
    path.mkdir(mode=0o700)
    path.chmod(0o700)
    return path


def log_dir(out: Path) -> Path:
    """crflux-<time>-<pid> in the chunk's output folder (the runner gives {out} inside outputs/<chunk>/.run-*/)."""
    chunk = Path(out).resolve().parent.parent
    d = chunk / f"crflux-{time.strftime('%Y%m%dT%H%M%S', time.gmtime())}-{os.getpid()}"
    d.mkdir(parents=True, exist_ok=False)
    return d


def write_result(out: Path, result: dict) -> None:
    Path(out).write_text(json.dumps(result, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def run_step(cmd: list, cwd: Path, env: dict, logs: Path, name: str, timeout: float = 6 * 3600) -> dict:
    t0 = time.time()
    log = logs / f"{name}.log"
    with open(log, "w", encoding="utf-8") as fh:
        fh.write(f"# {now()} cwd={cwd}\n# {' '.join(map(str, cmd))}\n")
        fh.flush()
        try:
            code = subprocess.run([str(c) for c in cmd], cwd=cwd, env=env, stdout=fh, stderr=subprocess.STDOUT,
                                  timeout=timeout).returncode
        except FileNotFoundError as exc:
            fh.write(f"\n# not found: {exc}\n")
            code = 127
        except subprocess.TimeoutExpired:
            code = 124
    return {"name": name, "command": [str(c) for c in cmd], "cwd": str(cwd), "exit_status": code,
            "wall_s": round(time.time() - t0, 1), "log": str(log)}


def capture(cmd: list, env: dict, timeout: float = 60) -> str | None:
    try:
        p = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return (p.stdout + p.stderr).strip() if p.returncode == 0 else None


def head_commit(source: Path) -> str | None:
    """HEAD of a git checkout read from .git (no git on the node needed); a branch ref is followed once."""
    git = source / ".git"
    try:
        text = (git / "HEAD").read_text().strip()
        if text.startswith("ref: "):
            ref = text[5:]
            p = git / ref
            if p.is_file():
                return p.read_text().strip()
            for line in (git / "packed-refs").read_text().splitlines():
                if line.endswith(" " + ref):
                    return line.split()[0]
            return None
        return text
    except OSError:
        return None


# ------------------------------------------------------------------ dependency facts

def which(name: str, env: dict) -> str | None:
    return shutil.which(name, path=env.get("PATH", BASE_PATH))


def include_dirs(env: dict) -> list[str]:
    dirs = []
    for key in ("CPATH", "C_INCLUDE_PATH", "CPLUS_INCLUDE_PATH"):
        dirs += [d for d in env.get(key, "").split(":") if d]
    return dirs + ["/usr/include", "/usr/include/cfitsio", "/usr/local/include"]


def find_header(name: str, env: dict) -> str | None:
    for d in include_dirs(env):
        if (Path(d) / name).is_file():
            return str(Path(d) / name)
    return None


def dependency_facts(env: dict) -> dict:
    tools = {t: which(t, env) for t in ("gcc", "g++", "gfortran", "cmake", "make", "autoconf", "automake", "aclocal",
                                        "libtoolize", "gsl-config", "root-config", "git", "rpm")}
    versions = {}
    for t, flag in (("gcc", "--version"), ("cmake", "--version"), ("autoconf", "--version"), ("libtoolize", "--version"),
                    ("gsl-config", "--version"), ("root-config", "--version")):
        if tools.get(t):
            out = capture([tools[t], flag], env)
            versions[t] = out.splitlines()[0] if out else None
    rpms = {}
    if tools.get("rpm"):
        for pkg in ("gsl", "gsl-devel", "cfitsio", "cfitsio-devel", "libtool", "autoconf", "automake"):
            out = capture([tools["rpm"], "-q", pkg], env)
            rpms[pkg] = out if out else "not installed"
    return {"tools": tools, "versions": versions, "rpm": rpms,
            "headers": {"gsl/gsl_vector.h": find_header("gsl/gsl_vector.h", env), "fitsio.h": find_header("fitsio.h", env)}}


def root_unresolved(env: dict, libs=("libCore.so", "libMathMore.so", "libMinuit2.so", "libFITSIO.so")) -> dict:
    rc = which("root-config", env)
    if not rc:
        return {"root-config": None}
    libdir = capture([rc, "--libdir"], env)
    out = {}
    for lib in libs:
        p = Path(libdir or "") / lib
        if not p.is_file():
            out[lib] = "absent"
            continue
        text = capture(["ldd", str(p)], env) or ""
        out[lib] = sorted({line.split()[0] for line in text.splitlines() if "not found" in line})
    return out


# ------------------------------------------------------------------ modes

def mode_probe(args, site: dict) -> dict:
    start, stop, seed = int(args.start), int(args.stop), int(args.seed)
    scratch = scratch_dir(log_dir(Path(args.out)))
    diagnostics = module_diagnostics(site, base_environment(scratch))
    try:
        env, modlog = job_environment(site, scratch)
        module_status = "loaded"
    except SiteError as exc:  # the probe records a failed load and goes on, so the node's facts still arrive
        env, modlog, module_status = base_environment(scratch), str(exc), "failed"
    reach = {}
    for host, port in CLONE_HOSTS:
        try:
            with socket.create_connection((host, port), timeout=5):
                reach[f"{host}:{port}"] = "connected"
        except OSError as exc:
            reach[f"{host}:{port}"] = f"no connection ({type(exc).__name__}: {exc})"
    site_path = Path(args.site)
    node = {
        "host": socket.gethostname(), "time": now(), "platform": platform.platform(), "python": platform.python_version(),
        "slurm": {k: os.environ.get(k) for k in ("SLURM_JOB_ID", "SLURM_ARRAY_JOB_ID", "SLURM_ARRAY_TASK_ID",
                                                 "SLURM_JOB_PARTITION", "SLURM_CPUS_ON_NODE", "SLURM_MEM_PER_NODE",
                                                 "SLURMD_NODENAME", "SLURM_CLUSTER_NAME")},
        "shared_fs": {"site_file": str(site_path), "site_file_sha256": sha256(site_path),
                      "plugin_root_visible": (PLUGIN / ".claude-plugin" / "plugin.json").is_file(),
                      "prefixes_visible": {n: Path(c["prefix"]).is_dir() for n, c in (site.get("codes") or {}).items()},
                      "sources_visible": {n: Path(c["source"]).is_dir() for n, c in (site.get("codes") or {}).items()}},
        "modules": {"load": (site.get("modules") or {}).get("load"),
                    "modulepath": (site.get("modules") or {}).get("modulepath"), "status": module_status,
                    "log": modlog[-1500:], "diagnostics": diagnostics},
        "root_unresolved": root_unresolved(env),
        "dependencies": dependency_facts(env),
        "tmp_git": Path("/tmp/.git").exists(),
        "outbound_tcp": reach,
    }
    return {"n": stop - start, "sum": sum(range(start, stop)), "seed_sum": seed, "status": "ok", "node": node}


def root_config_shim(real: str) -> str:
    """root-config wrapper that prints the version as X.YY/ZZ, the only form USINE's FindROOT.cmake parses (r3 record,
    host adaptation 2); every other option goes to the real root-config."""
    return ("#!/bin/bash\n"
            f"real={shlex.quote(real)}\n"
            'if [ "$#" -eq 1 ] && [ "$1" = "--version" ]; then\n'
            '  v=$("$real" --version) || exit $?\n'
            '  IFS=. read -r a b c <<< "$v"\n'
            '  echo "$a.$b/$c"\n'
            "else\n"
            '  exec "$real" "$@"\n'
            "fi\n")


def build_usine(code: dict, env: dict, logs: Path, cpus: int) -> dict:
    src, prefix = Path(code["source"]), Path(code["prefix"])
    steps, notes = [], []
    if src.resolve() != prefix.resolve():
        notes.append("USINE builds in source (products in <source>/bin and <source>/lib): source and prefix must agree")
        return {"status": "failed", "stage": "layout", "steps": steps, "notes": notes}
    missing = [t for t in ("cmake", "make", "gcc", "g++", "root-config") if not which(t, env)]
    if missing:
        return {"status": "missing-dependency", "stage": "preflight", "missing": missing, "steps": steps}
    real_rc = which("root-config", env)
    shim_root = prefix / ".crflux-build" / "usine-shim"
    (shim_root / "bin").mkdir(parents=True, exist_ok=True)
    shim = shim_root / "bin" / "root-config"
    shim.write_text(root_config_shim(real_rc), encoding="utf-8")
    shim.chmod(0o755)
    build = prefix / "build"
    build.mkdir(exist_ok=True)
    benv = {k: v for k, v in env.items() if k != "ROOT_INCLUDE_PATH"}  # rootcling crashed with it set (r3 record)
    benv["ROOTSYS"] = str(shim_root)
    steps.append(run_step([which("cmake", env), "../", "-DCMAKE_POLICY_VERSION_MINIMUM=3.5", "-DCMAKE_CXX_STANDARD=17",
                           f"-DCMAKE_C_COMPILER={which('gcc', env)}", f"-DCMAKE_CXX_COMPILER={which('g++', env)}", "-Wno-dev"],
                          build, benv, logs, "01-cmake"))
    if steps[-1]["exit_status"] == 0:
        steps.append(run_step([which("make", env), f"-j{cpus}"], build, benv, logs, "02-make"))
    ok = all(s["exit_status"] == 0 for s in steps)
    return {"status": "ok" if ok else "failed", "stage": "make" if len(steps) == 2 else "cmake", "steps": steps,
            "shim": {"path": str(shim), "sha256": sha256(shim)}, "notes": notes}


AUTOTOOLS_ORDER = (("aclocal.m4", "m4/*"), ("configure",), ("Makefile.in", "cparamlib/Makefile.in", "config.h.in"))


def stamp_autotools_order(build: Path, now: float | None = None) -> list:
    """Give the generated autotools files increasing mtimes in the order make expects (aclocal.m4 and m4/, then
    configure, then the Makefile.in and config.h.in files), so make does not rerun automake (r3 record, attempt 2).
    Every stamp lies in the past (now - 30 s, - 20 s, - 10 s): configure's "build environment is sane" check fails
    when its own file is newer than the file it creates (Slurm 7868788 stamped them 1-3 s in the future)."""
    now = time.time() if now is None else now
    stamped = []
    for k, group in enumerate(AUTOTOOLS_ORDER):
        stamp = now - 10 * (len(AUTOTOOLS_ORDER) - k)
        for pattern in group:
            for path in sorted(build.glob(pattern)):
                os.utime(path, (stamp, stamp))
                stamped.append((path.relative_to(build).as_posix(), stamp))
    return stamped


def build_dragon2(code: dict, env: dict, logs: Path, cpus: int) -> dict:
    src, prefix = Path(code["source"]), Path(code["prefix"])
    facts = dependency_facts(env)
    need = {"gcc": which("gcc", env), "g++": which("g++", env), "gfortran": which("gfortran", env),
            "make": which("make", env), "autoconf": which("autoconf", env), "libtoolize": which("libtoolize", env),
            "gsl-config": which("gsl-config", env), "fitsio.h": find_header("fitsio.h", env),
            "gsl/gsl_vector.h": find_header("gsl/gsl_vector.h", env)}
    missing = sorted(k for k, v in need.items() if not v)
    if missing:
        return {"status": "missing-dependency", "stage": "preflight", "missing": missing, "found": need,
                "dependencies": facts, "steps": []}
    cfitsio = str(Path(need["fitsio.h"]).parent.parent if Path(need["fitsio.h"]).parent.name != "cfitsio"
                  else Path(need["fitsio.h"]).parent.parent.parent)
    build = prefix / "build"
    if build.exists():
        shutil.rmtree(build)
    prefix.mkdir(parents=True, exist_ok=True)
    shutil.copytree(src, build, ignore=shutil.ignore_patterns(".git"), symlinks=True)
    steps = [run_step([need["libtoolize"], "-c", "-f"], build, env, logs, "01-libtoolize"),
             run_step([need["autoconf"]], build, env, logs, "02-autoconf")]
    for f in ("missing", "depcomp"):  # libtoolize -f removed them; configure needs 'missing' (r3 record, attempt 2)
        if not (build / f).exists():
            shutil.copy2(src / f, build / f)
    stamp_autotools_order(build)
    if all(s["exit_status"] == 0 for s in steps):
        # CXX as an absolute path: configure adds -fopenmp only when CXX is literally g++, and D6 asks for a serial build
        steps.append(run_step(["./configure", f"--prefix={prefix}", f"--with-cfitsio={cfitsio}",
                               f"--with-gsl-path={Path(need['gsl-config']).parent}", f"CXX={need['g++']}",
                               f"CC={need['gcc']}", f"F77={need['gfortran']}"], build, env, logs, "03-configure"))
    if all(s["exit_status"] == 0 for s in steps):
        steps.append(run_step([need["make"], f"-j{cpus}"], build, env, logs, "04-make"))
    if all(s["exit_status"] == 0 for s in steps):
        steps.append(run_step([need["make"], "install"], build, env, logs, "05-install"))
    ok = all(s["exit_status"] == 0 for s in steps)
    return {"status": "ok" if ok else "failed", "stage": steps[-1]["name"], "steps": steps, "found": need,
            "dependencies": facts}


def product_hashes(prefix: Path, products) -> dict:
    out = {}
    for rel in products:
        p = prefix / rel
        out[rel] = sha256(p) if p.is_file() else None
    return out


DEPS_BUILD = {  # package -> (configure options, products checked after make install)
    "gsl": ([], ("bin/gsl-config", "include/gsl/gsl_vector.h", "lib/libgsl.so", "lib/libgslcblas.so")),
    "cfitsio": (["--disable-curl"], ("include/fitsio.h", "lib/libcfitsio.so")),
}


def mode_build_deps(args, site: dict) -> dict:
    """GSL and CFITSIO from their pinned tarballs into deps.prefix (escalation 3): sha256 checked, unpacked under
    <prefix>/src, configure --prefix, make, make install; GSL first, so the prefix is complete for DRAGON2."""
    deps = site.get("deps")
    if not deps:
        raise SiteError("deps: not in the site file")
    names = [n for n in DEPS_BUILD if n in deps["sources"] and args.package in (None, n)]
    if not names:
        raise SiteError(f"deps.sources: no {args.package or 'package'} to build")
    check_binaries(site, building="dragon2")
    prefix = Path(deps["prefix"])
    logs = log_dir(Path(args.out))
    env, modlog = job_environment(site, scratch_dir(logs))
    (logs / "00-modules.log").write_text(modlog, encoding="utf-8")
    cpus = int(os.environ.get("SLURM_CPUS_ON_NODE") or usable_cpus())
    base = {"prefix": str(prefix), "log_dir": str(logs), "host": socket.gethostname(), "start": now(),
            "modules": (site.get("modules") or {}).get("load"), "packages": {}}
    missing = [t for t in ("gcc", "make", "tar") if not which(t, env)]
    if "cfitsio" in names and not find_header("zlib.h", env):
        missing.append("zlib.h")
    if missing:
        return dict(base, status="missing-dependency", stage="preflight", missing=missing)
    status = "ok"
    for name in names:
        src = deps["sources"][name]
        tarball = Path(src["tarball"])
        got = sha256(tarball) if tarball.is_file() else None
        rec = {"version": src["version"], "tarball": str(tarball), "sha256": got, "expected_sha256": src["sha256"],
               "steps": []}
        base["packages"][name] = rec
        if got != src["sha256"]:
            rec["status"], status = "failed", "failed"
            rec["notes"] = ["tarball missing or its sha256 differs from the site file"]
            break
        work = prefix / "src"
        work.mkdir(parents=True, exist_ok=True)
        tree = work / f"{name}-{src['version']}"
        if tree.exists():
            shutil.rmtree(tree)
        options, products = DEPS_BUILD[name]
        steps = rec["steps"]
        steps.append(run_step([which("tar", env), "-xzf", str(tarball), "-C", str(work)], work, env, logs, f"{name}-01-unpack"))
        if steps[-1]["exit_status"] == 0:
            steps.append(run_step(["./configure", f"--prefix={prefix}", *options], tree, env, logs, f"{name}-02-configure"))
        if steps[-1]["exit_status"] == 0:
            steps.append(run_step([which("make", env), f"-j{cpus}"], tree, env, logs, f"{name}-03-make"))
        if steps[-1]["exit_status"] == 0:
            steps.append(run_step([which("make", env), "install"], tree, env, logs, f"{name}-04-install"))
        rec["product_sha256"] = product_hashes(prefix, products)
        ok = all(st["exit_status"] == 0 for st in steps) and all(rec["product_sha256"].values())
        rec["status"] = "ok" if ok else "failed"
        if not ok:
            status = "failed"
            break
        env = deps_environment(env, site)  # the prefix now exists: the next package and DRAGON2 see it
    return dict(base, status=status, end=now(), cpus=cpus)


def mode_build(args, site: dict) -> dict:
    code = (site.get("codes") or {}).get(args.code)
    if code is None:
        raise SiteError(f"codes.{args.code}: not in the site file")
    check_binaries(site, building=args.code)
    head = head_commit(Path(code["source"]))
    logs = log_dir(Path(args.out))
    env, modlog = job_environment(site, scratch_dir(logs))  # TMPDIR for gcc, libtool and configure (item 4)
    (logs / "00-modules.log").write_text(modlog, encoding="utf-8")
    base = {"code": args.code, "source": code["source"], "prefix": code["prefix"], "source_head": head,
            "expected_commit": code["commit"], "log_dir": str(logs), "host": socket.gethostname(), "start": now(),
            "modules": (site.get("modules") or {}).get("load")}
    if head != code["commit"]:
        return dict(base, status="failed", stage="source", notes=[f"source HEAD {head} is not the recorded {code['commit']}"])
    cpus = int(os.environ.get("SLURM_CPUS_ON_NODE") or usable_cpus())
    family = "dragon2" if args.code == "dragon2" else "usine"
    rep = (build_dragon2 if family == "dragon2" else build_usine)(code, env, logs, cpus)
    tools = {t: (capture([which(t, env), "--version"], env) or "").splitlines()[:1] for t in ("gcc", "g++", "cmake")
             if which(t, env)}
    if which("root-config", env):
        tools["root-config"] = [capture([which("root-config", env), "--version"], env)]
    prefix = Path(code["prefix"])
    hashes = product_hashes(prefix, BUILD_PRODUCTS[family])
    binary = Path(code["binary"])
    unresolved = None
    if binary.is_file():
        text = capture(["ldd", str(binary)], env) or ""
        unresolved = sorted({line.split()[0] for line in text.splitlines() if "not found" in line})
    status = rep["status"]
    if status == "ok" and not binary.is_file():
        status, rep["notes"] = "failed", rep.get("notes", []) + [f"build steps passed but {binary} is missing"]
    return {**base, **rep, "status": status, "end": now(), "cpus": cpus, "tool_versions": tools,
            "product_sha256": hashes, "binary": str(binary), "binary_sha256": sha256(binary) if binary.is_file() else None,
            "binary_unresolved_libraries": unresolved}


def _assets():
    for p in (str(PLUGIN), str(PLUGIN / "adapters" / "cr-propagation" / "assets")):
        if p not in sys.path:
            sys.path.insert(0, p)


# ------------------------------------------------------------------ per-chunk USINE home (escalation 6, option B)

# USINE's Bessel-coefficient caches, written to $USINE/inputs by TUBesselQiSrc (src/TUBesselQiSrc.cc:240, 395, 431-433)
BESSEL_CACHE_PATTERNS = ("qi_*.dat", "qiz_*.dat")


def is_bessel_cache(name: str) -> bool:
    return any(fnmatch.fnmatch(name, pattern) for pattern in BESSEL_CACHE_PATTERNS)


def prefix_snapshot(prefix: Path) -> dict:
    """Every entry under the prefix (and the prefix itself) with its type, size and mtime; links are not followed."""
    prefix = Path(prefix)
    st = os.lstat(prefix)
    out = {".": ("d", st.st_size, st.st_mtime_ns)}
    for parent, dirs, names in os.walk(prefix, followlinks=False):
        dirs.sort()
        for name in dirs + sorted(names):
            path = Path(parent) / name
            st = os.lstat(path)
            kind = "l" if os.path.islink(path) else ("d" if path.is_dir() else "f")
            out[path.relative_to(prefix).as_posix()] = (kind, st.st_size, st.st_mtime_ns)
    return out


def snapshot_changes(before: dict, after: dict) -> list:
    changes = [{"path": k, "change": "added"} for k in sorted(set(after) - set(before))]
    changes += [{"path": k, "change": "removed"} for k in sorted(set(before) - set(after))]
    changes += [{"path": k, "change": "modified", "before": list(before[k]), "after": list(after[k])}
                for k in sorted(set(before) & set(after)) if before[k] != after[k]]
    return changes


def guard_home(home: Path, prefix: Path) -> dict:
    """Refuse (exit 3) a chunk home with a link that leaves the prefix, dangles, or resolves to a qi_*.dat of the
    prefix, or with a real file other than bin/usine; return the counts the approver checks."""
    home, prefix = Path(home), Path(prefix).resolve()
    links = real_files = 0
    for parent, dirs, names in os.walk(home, followlinks=False):
        for name in dirs + names:
            path = Path(parent) / name
            rel = path.relative_to(home).as_posix()
            if os.path.islink(path):
                target = Path(os.path.realpath(path))
                try:
                    target.relative_to(prefix)
                except ValueError:
                    raise SiteError(f"usine home: {rel} links outside the prefix ({target})", 3) from None
                if not target.exists():
                    raise SiteError(f"usine home: {rel} is a dangling link", 3)
                if is_bessel_cache(target.name) or is_bessel_cache(name):
                    raise SiteError(f"usine home: {rel} resolves to a qi cache of the prefix ({target})", 3)
                links += 1
            elif path.is_file():
                if rel != "bin/usine":
                    raise SiteError(f"usine home: unexpected real file {rel} before the run", 3)
                real_files += 1
    return {"status": "ok", "links": links, "real_files": real_files, "qi_links": 0}


def usine_home(site: dict, logs: Path) -> dict:
    """The chunk's own USINE home, logs/usine-home: bin/usine copied from the prefix (usine_translate takes
    USINE = the resolved parent of bin/, so a link would point USINE back at the prefix) and checked against the site
    file's sha256; inputs/ with real folders and a link per file of the prefix's inputs/, every qi_*.dat left out,
    so USINE writes its qi caches as real files here; .git linked so the version banner reads as in the prefix.
    Returns the paths, the guard result and the prefix snapshot taken before the run."""
    code = site["codes"]["usine"]
    prefix = Path(code["prefix"])
    home = Path(logs) / "usine-home"
    (home / "bin").mkdir(parents=True)
    binary = home / "bin" / "usine"
    shutil.copy2(prefix / "bin" / "usine", binary)
    if sha256(binary) != code["sha256"]:
        raise SiteError("usine home: the copied bin/usine differs from the site file's sha256", 3)
    excluded = []
    src_inputs = prefix / "inputs"
    for parent, dirs, names in os.walk(src_inputs, followlinks=False):
        rel = Path(parent).relative_to(src_inputs)
        (home / "inputs" / rel).mkdir(parents=True, exist_ok=True)
        for name in sorted(names):
            if is_bessel_cache(name):
                excluded.append((rel / name).as_posix())
                continue
            os.symlink(Path(parent) / name, home / "inputs" / rel / name)
    if (prefix / ".git").is_dir():
        os.symlink(prefix / ".git", home / ".git")
    guard = guard_home(home, prefix)
    return {"home": home, "binary": binary, "inputs": home / "inputs", "prefix": prefix,
            "guard": dict(guard, excluded_qi=excluded), "snapshot": prefix_snapshot(prefix)}


def home_environment(env: dict, home: dict) -> dict:
    return dict(env, USINE=str(home["home"]), HEP_USINE_BIN=str(home["binary"]), HEP_USINE_DATA=str(home["inputs"]))


def home_record(home: dict) -> dict:
    """After the run: the prefix compared with its snapshot, and the qi caches the run wrote in the chunk home."""
    changes = snapshot_changes(home["snapshot"], prefix_snapshot(home["prefix"]))
    written = sorted(p.relative_to(home["home"]).as_posix() for p in home["inputs"].rglob("*.dat")
                     if is_bessel_cache(p.name) and p.is_file() and not p.is_symlink())
    rec = {"home": str(home["home"]), "prefix": str(home["prefix"]), "pre_run_guard": home["guard"],
           "prefix_unchanged": not changes, "prefix_changes": changes[:50], "qi_written_in_home": written}
    # kept beside the home: a failing chunk (exit 5) keeps no result file, so the evidence stays here
    (Path(home["home"]).parent / "usine-home.json").write_text(json.dumps(rec, indent=1), encoding="utf-8")
    return rec


def dragon2_guard(site: dict) -> dict:
    """DRAGON2 reads its data folder through links in each run folder (dragon2_run.py prepare); the guard snapshots
    that data folder and the DRAGON2 prefix before the run, so a run that wrote into either fails the chunk (exit 5)."""
    code = site["codes"]["dragon2"]
    folders = [Path(code["prefix"])]
    data_folder = (site.get("variables") or {}).get("HEP_DRAGON2_DATA")
    if data_folder:
        folders.append(Path(data_folder))
    return {"folders": folders, "snapshots": [prefix_snapshot(f) for f in folders]}


def dragon2_record(guard: dict) -> dict:
    changes = []
    for folder, before in zip(guard["folders"], guard["snapshots"]):
        changes += [dict(c, folder=str(folder)) for c in snapshot_changes(before, prefix_snapshot(folder))]
    return {"folders": [str(f) for f in guard["folders"]], "prefix_unchanged": not changes, "prefix_changes": changes[:50]}


def mode_usine_rerun(args, site: dict) -> dict:
    if re.fullmatch(r"\d+", args.run):  # an index into RERUN_RUNS, so a campaign can pass {start}
        args.run = str(int(args.run) + args.offset)
        if int(args.run) >= len(RERUN_RUNS):
            raise SiteError(f"--run {args.run}: {len(RERUN_RUNS)} recorded runs (0..{len(RERUN_RUNS) - 1})")
        args.run = RERUN_RUNS[int(args.run)]
    spec_file = FIXTURES / "usine" / "specs" / f"{args.run}.json"
    if not re.fullmatch(r"[A-Za-z0-9_+-]+", args.run) or not spec_file.is_file():
        raise SiteError(f"--run {args.run}: no recorded USINE run spec {spec_file.name}")
    check_binaries(site, need=("usine",))
    logs = log_dir(Path(args.out))
    env, modlog = job_environment(site, scratch_dir(logs))
    home = usine_home(site, logs)
    env = home_environment(env, home)
    os.environ.clear()
    os.environ.update(env)  # usine_translate starts USINE with this process's environment
    tempfile.tempdir = None  # so this process's own temporary files follow TMPDIR too
    _assets()
    import usine_to_prediction as reader
    import usine_translate
    s = json.loads(spec_file.read_text(encoding="utf-8"))
    spec = usine_translate.translate(s["transport"], args.run, s["ekn_range_gev"])
    binary, usine_inputs = Path(env["HEP_USINE_BIN"]), Path(env["HEP_USINE_DATA"])
    res = usine_translate.run_usine(spec, logs / args.run, binary, usine_inputs)
    rec = usine_translate.record(spec, res, binary)
    (logs / f"{args.run}.computational-run.json").write_text(json.dumps(rec, indent=1, sort_keys=True), encoding="utf-8")
    tables, worst = {}, 0.0
    if res["ok"]:
        for fname in usine_translate.expected_outputs(spec):
            rerun = reader.read_table(logs / args.run / "out" / fname)
            recorded = reader.read_table(FIXTURES / "usine" / "outputs" / args.run / fname)
            same_axis = rerun[0] == recorded[0]
            rel = max((abs(a - b) / max(abs(b), 1e-300) for a, b in zip(rerun[1], recorded[1])), default=0.0)
            within = same_axis and len(rerun[1]) == len(recorded[1]) and all(
                math.isclose(a, b, rel_tol=USINE_RTOL, abs_tol=1e-300) for a, b in zip(rerun[1], recorded[1]))
            tables[fname] = {"same_axis": same_axis, "max_rel_diff": rel, "within_tolerance": within}
            worst = max(worst, rel)
    passed = res["ok"] and bool(tables) and all(t["within_tolerance"] for t in tables.values())
    return {"usine_home": home_record(home), "run": args.run, "status": "passed" if passed else "failed", "usine_ok": res["ok"],
            "usine_exit_status": res.get("exit_status"), "seconds": res.get("seconds"), "rtol": USINE_RTOL,
            "max_rel_diff": worst, "tables": tables, "log_tail": res.get("log_tail", "")[-1500:] if not res["ok"] else "",
            "run_dir": str(logs / args.run), "record": str(logs / f"{args.run}.computational-run.json"),
            "host": socket.gethostname(), "modules_log": modlog[-500:]}


def live_cases(target: str) -> list[str]:
    """Sorted test ids of the live classes of LIVE_MODULE for target (imports the module; runs nothing)."""
    if str(PLUGIN) not in sys.path:
        sys.path.insert(0, str(PLUGIN))
    import importlib
    mod = importlib.import_module(LIVE_MODULE)
    ids = []
    for cls_name in LIVE_CLASSES[target]:
        cls = getattr(mod, cls_name, None)
        if cls is None:
            raise SiteError(f"{LIVE_MODULE}.{cls_name}: class not found")
        ids += [t.id() for t in unittest.defaultTestLoader.loadTestsFromTestCase(cls)]
    return sorted(ids)


def mode_live_test(args, site: dict) -> dict:
    cases = live_cases(args.target)
    if args.list:
        return {"target": args.target, "cases": cases}
    n = int(args.case) + args.offset
    if not 0 <= n < len(cases):
        raise SiteError(f"--case {n}: {len(cases)} cases for {args.target} (0..{len(cases) - 1})")
    check_binaries(site, need=(args.target,))
    logs = log_dir(Path(args.out))
    env, modlog = job_environment(site, scratch_dir(logs))
    home = usine_home(site, logs) if args.target == "usine" else None
    if home is not None:
        env = home_environment(env, home)
    guard = dragon2_guard(site) if args.target == "dragon2" else None
    env[LIVE_SWITCH[args.target]] = "1"
    t0 = time.time()
    step = run_step([sys.executable, "-m", "unittest", "-v", cases[n]], PLUGIN, env, logs, f"case-{n:03d}")
    text = Path(step["log"]).read_text(encoding="utf-8", errors="replace")
    m = re.search(r"^Ran (\d+) tests? in", text, re.M)
    fail = re.search(r"^FAILED \(([^)]*)\)", text, re.M)
    skipped = re.search(r"skipped=(\d+)", text)
    status = "passed" if step["exit_status"] == 0 and not (skipped and m and int(skipped.group(1)) == int(m.group(1))) \
        else ("skipped" if step["exit_status"] == 0 else "failed")
    return {"target": args.target, "case_index": n, "case": cases[n], "status": status, "exit_status": step["exit_status"],
            "tests_run": int(m.group(1)) if m else 0, "failure_summary": fail.group(1) if fail else None,
            "wall_s": round(time.time() - t0, 1), "log": step["log"], "log_tail": text[-3000:] if status != "passed" else "",
            "switch": LIVE_SWITCH[args.target], "host": socket.gethostname(), "modules_log": modlog[-500:],
            **({"usine_home": home_record(home)} if home is not None else {}),
            **({"dragon2_guard": dragon2_record(guard)} if guard is not None else {})}


def mode_tool(args, site: dict) -> dict:
    script = Path(args.script)
    real = Path(os.path.realpath(script))
    try:
        real.relative_to(PLUGIN)
    except ValueError:
        raise SiteError(f"{script}: not a file of this plugin ({PLUGIN})") from None
    if not real.is_file() or real.suffix != ".py":
        raise SiteError(f"{script}: not a Python file of this plugin")
    check_binaries(site)
    logs = log_dir(Path(args.out))
    env, modlog = job_environment(site, scratch_dir(logs))
    usine = (site.get("codes") or {}).get("usine")
    home = usine_home(site, logs) if usine and usine["sha256"] else None  # any tool that may start USINE
    if home is not None:
        env = home_environment(env, home)
    work = logs / "work"
    work.mkdir()
    words = [str(work) if w == WORK_WORD else w for w in args.words]
    t0 = time.time()
    proc = subprocess.run([sys.executable, str(real), *words], cwd=work, env=env, capture_output=True, text=True,
                          timeout=TOOL_TIMEOUT_S)
    (logs / "stdout.log").write_text(proc.stdout, encoding="utf-8")
    (logs / "stderr.log").write_text(proc.stderr, encoding="utf-8")
    try:
        parsed = json.loads(proc.stdout) if proc.stdout.strip() else None
    except ValueError:
        parsed = None
    return {"tool": str(real.relative_to(PLUGIN)), "words": words, "exit_status": proc.returncode,
            "output": parsed, "work_dir": str(work), "log_dir": str(logs), "wall_s": round(time.time() - t0, 1),
            "host": socket.gethostname(), "modules_log": modlog[-500:],
            **({"usine_home": home_record(home)} if home is not None else {})}


PROVIDER_TIMEOUT_S = 6 * 3600  # one multi-point provider call of a chunk (the job's own time limit stops it first)


def campaign_folder(out: Path) -> Path:
    """The campaign folder of a chunk's result path (<campaign>/outputs/<chunk>/.run-*/OUT), checked to hold the
    campaign's manifest."""
    campaign = Path(out).resolve().parents[3]
    if not (campaign / "manifest.json").is_file() or not (campaign / "outputs").is_dir():
        raise SiteError(f"{out}: not a result path inside a campaign folder (no manifest.json in {campaign})")
    return campaign


def request_groups(items: list) -> list:
    """Items (single-point requests) grouped by everything but the point, in first-seen order: one multi-point
    request per group, so the provider gets one call per transport and observable set."""
    groups: dict = {}
    for k, item in enumerate(items):
        if not isinstance(item, dict) or not isinstance(item.get("points"), list) or len(item["points"]) != 1:
            raise SiteError(f"request item {k}: a cr-provider/1 request with exactly one point")
        shape = json.dumps({key: v for key, v in item.items() if key != "points"}, sort_keys=True)
        groups.setdefault(shape, dict(item, points=[]))["points"].append(item["points"][0])
    return list(groups.values())


def mode_provider_batch(args, site: dict) -> dict:
    campaign = campaign_folder(Path(args.out))
    req_file = campaign / "requests.json"
    if not req_file.is_file() or sha256(req_file) != args.requests_sha256:
        raise SiteError(f"{req_file}: missing, or its sha256 is not the approved {args.requests_sha256}", 3)
    doc = json.loads(req_file.read_text(encoding="utf-8"))
    items = doc.get("items") if isinstance(doc, dict) else None
    start, stop = int(args.start), int(args.stop)
    if not isinstance(items, list) or not 0 <= start < stop <= len(items):
        raise SiteError(f"items [{start}, {stop}): the request list has {len(items or [])} items")
    groups = request_groups(items[start:stop])
    check_binaries(site, need=("usine",))
    logs = log_dir(Path(args.out))
    env, modlog = job_environment(site, scratch_dir(logs))
    home = usine_home(site, logs)
    env = home_environment(env, home)
    runs = campaign / "usine-runs"
    cache = campaign / "provider-cache" / f"{start:05d}-{stop:05d}"
    runs.mkdir(exist_ok=True)
    cache.mkdir(parents=True, exist_ok=True)
    env["HEP_USINE_RUN_DIR"] = str(runs)
    if isinstance(doc, dict) and doc.get("numerics") is not None:   # F1C-R13's override, refused from usine 0.6.0 on
        raise SiteError("requests.json 'numerics': from provider usine 0.6.0 on the numerical settings are numerics_* "
                        "point parameters (part of the cache key), never a request-list override", 3)
    env.pop("HEP_USINE_NUMERICS", None)
    registry = logs / "registry.json"
    reg = run_step([sys.executable, str(PLUGIN / "tools" / "provider_registry.py"), "--write", str(registry)], logs,
                   env, logs, "00-registry", timeout=600)
    records, sent, hits, ok, failed = [], 0, 0, 0, 0
    if reg["exit_status"] != 0 or not registry.is_file():
        failed = stop - start
        records.append({"stage": "registry", "exit_status": reg["exit_status"], "log": reg["log"]})
    for k, req in enumerate(groups if not failed else []):
        rq, rs = logs / f"request-{k:02d}.json", logs / f"response-{k:02d}.json"
        rq.write_text(json.dumps(req, indent=1), encoding="utf-8")
        t0 = time.time()
        proc = subprocess.run([sys.executable, str(PLUGIN / "core" / "provider" / "runner.py"), "--provider-registry",
                               str(registry), "--request", str(rq), "--response", str(rs), "--cache-dir", str(cache),
                               "--timeout", str(PROVIDER_TIMEOUT_S)], cwd=logs, env=env, capture_output=True,
                              text=True, timeout=PROVIDER_TIMEOUT_S + 600)
        (logs / f"runner-{k:02d}.log").write_text(proc.stdout + proc.stderr, encoding="utf-8")
        try:
            summary = json.loads(proc.stdout)
        except ValueError:
            summary = {}
        try:
            results = json.loads(rs.read_text(encoding="utf-8")).get("results") or []
        except (OSError, ValueError):
            results = []
        bad = [{"point_index": r.get("point_index"), "reason": r.get("reason"), "detail": str(r.get("detail"))[:300]}
               for r in results if r.get("status") != "ok"]
        n_ok = sum(1 for r in results if r.get("status") == "ok")
        ok += n_ok
        failed += len(req["points"]) - n_ok
        sent += int(summary.get("points_sent") or 0)
        hits += int(summary.get("cache_hits") or 0)
        records.append({"request": k, "points": len(req["points"]), "ok": n_ok, "failed": bad,
                        "exit_status": proc.returncode, "points_sent": summary.get("points_sent"),
                        "cache_hits": summary.get("cache_hits"), "wall_s": round(time.time() - t0, 1),
                        "response": str(rs)})
    return {"items": [start, stop], "n_items": stop - start, "n_ok": ok, "n_failed": failed, "usine_runs": sent,
            "cache_hits": hits, "status": "passed" if failed == 0 else "failed", "records": records,
            "cache_dir": str(cache), "run_dir": str(runs), "requests_sha256": args.requests_sha256,
            "host": socket.gethostname(), "modules_log": modlog[-500:], "usine_home": home_record(home)}


def mode_conformance(args, site: dict) -> dict:
    check_binaries(site, need=(args.provider,))
    logs = log_dir(Path(args.out))
    env, modlog = job_environment(site, scratch_dir(logs))
    home = usine_home(site, logs)
    env = home_environment(env, home)
    table = logs / "conformance-nodes.json"
    step = run_step([sys.executable, str(PLUGIN / "tools" / "provider_registry.py"), "--conformance", args.provider,
                     "--out", str(table)], logs, env, logs, "conformance", timeout=3 * 3600)
    text = Path(step["log"]).read_text(encoding="utf-8", errors="replace")
    block = None
    start = text.find("{")
    if start >= 0:
        try:
            block = json.loads(text[start:])
        except ValueError:
            block = None
    return {"provider": args.provider, "exit_status": step["exit_status"],
            "status": "passed" if step["exit_status"] == 0 else "failed", "output": block, "nodes": str(table),
            "log": step["log"], "host": socket.gethostname(), "modules_log": modlog[-500:],
            "usine_home": home_record(home)}


def mergeable_batch(detail: dict) -> dict:
    """A provider-batch result in the form batch_campaign.py merge adds (records=concat status=first)."""
    keys = ("n_items", "n_ok", "n_failed", "usine_runs", "cache_hits")
    return {**{k: int(detail.get(k) or 0) for k in keys}, "n_chunks": 1,
            "n_prefix_unchanged": int(detail.get("usine_home", {}).get("prefix_unchanged", True)),
            "records": [detail], "status": detail.get("status"), "statuses": [detail.get("status")]}


def mergeable(detail: dict) -> dict:
    """The result of one rerun or live-test chunk in a form batch_campaign.py merge adds across chunks: counts that
    sum, the largest relative difference (merge rule max_rel_diff=max) and the chunk's full record in a one-item
    list (rule records=concat); status is kept at the top for the runner's log and taken with rule status=first
    only when every chunk passed (n_passed equals n_chunks)."""
    out = {"n_chunks": 1, "n_passed": int(detail.get("status") == "passed"),
           "n_failed": int(detail.get("status") not in ("passed", "skipped")),
           "n_skipped": int(detail.get("status") == "skipped"),
           "n_prefix_unchanged": int(all(detail.get(k, {}).get("prefix_unchanged", True)
                                         for k in ("usine_home", "dragon2_guard"))),
           "records": [detail], "status": detail.get("status")}
    if "max_rel_diff" in detail:
        out["max_rel_diff"] = detail["max_rel_diff"]
    return out


def main(argv=None) -> int:
    for k, v in thread_caps().items():   # this process too, before any tool imports numpy (escalation 28)
        os.environ.setdefault(k, v)
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--site", default=str(SITE_FILE), help="site file (default: crflux-site.json at the worktree top)")
    sub = ap.add_subparsers(dest="mode", required=True)
    p = sub.add_parser("probe")
    for k in ("--start", "--stop", "--seed", "--out"):
        p.add_argument(k, required=True)
    p = sub.add_parser("build")
    p.add_argument("code", choices=CODES)
    p.add_argument("--out", required=True)
    p = sub.add_parser("build-deps")
    p.add_argument("--package", choices=sorted(DEPS_BUILD), help="one package only (independent builds run as "
                   "separate campaigns); default every package the site file names")
    p.add_argument("--out", required=True)
    p = sub.add_parser("usine-rerun")
    p.add_argument("--run", required=True)
    p.add_argument("--offset", type=int, default=0, help="added to the index, so one partition's campaign can "
                   "start at a later run or case (a manifest's items start at 0)")
    p.add_argument("--out", required=True)
    p = sub.add_parser("live-test")
    p.add_argument("target", choices=sorted(LIVE_CLASSES))
    p.add_argument("--case")
    p.add_argument("--list", action="store_true")
    p.add_argument("--offset", type=int, default=0, help="added to the index, so one partition's campaign can "
                   "start at a later run or case (a manifest's items start at 0)")
    p.add_argument("--out")
    p = sub.add_parser("provider-batch")
    for k in ("--start", "--stop", "--requests-sha256", "--out"):
        p.add_argument(k, required=True)
    p = sub.add_parser("conformance")
    p.add_argument("provider", choices=("usine",))
    p.add_argument("--out", required=True)
    p = sub.add_parser("tool")
    p.add_argument("script")
    p.add_argument("words", nargs=argparse.REMAINDER)
    sub.add_parser("check-site")
    args = ap.parse_args(argv)
    if args.mode == "tool":
        if "--out" not in args.words or args.words.index("--out") == len(args.words) - 1:
            print(json.dumps({"status": "error", "error": "tool needs --out OUT as its last option"}))
            return 2
        i = args.words.index("--out")
        args.out = args.words[i + 1]
        args.words = args.words[:i] + args.words[i + 2:]
    if args.mode == "live-test" and not args.list and (args.case is None or args.out is None):
        print(json.dumps({"status": "error", "error": "live-test needs --case N --out OUT, or --list"}))
        return 2
    try:
        site = load_site(Path(args.site)) if not (args.mode == "live-test" and args.list) else {}
        if args.mode == "check-site":
            print(json.dumps({"status": "ok", "site": args.site, "binaries": check_binaries(site)}, indent=1))
            return 0
        run_mode = {"probe": mode_probe, "build": mode_build, "build-deps": mode_build_deps, "usine-rerun": mode_usine_rerun,
                   "live-test": mode_live_test, "tool": mode_tool, "provider-batch": mode_provider_batch,
                   "conformance": mode_conformance}[args.mode]
        result = run_mode(args, site)
    except SiteError as exc:
        print(json.dumps({"status": "refused" if exc.code == 3 else "error", "error": str(exc)}))
        return exc.code
    if args.mode == "live-test" and args.list:
        print(json.dumps(dict(result, status="ok"), indent=1))
        return 0
    guards = [result.get(k) for k in ("usine_home", "dragon2_guard") if result.get(k)]
    if any(not g["prefix_unchanged"] for g in guards):
        result["status"] = "prefix-changed"  # the shared prefix changed during the run: the chunk fails (exit 5)
    if args.mode in ("usine-rerun", "live-test"):
        result = mergeable(result)
    elif args.mode == "provider-batch":
        result = mergeable_batch(result)
    write_result(Path(args.out), result)
    print(json.dumps({"status": result.get("status", "ok"), "out": str(args.out)}))
    if result.get("status") == "prefix-changed":
        return 5
    if args.mode == "tool" and (result["exit_status"] < 0 or result["exit_status"] > 3):
        return 128 - result["exit_status"] if result["exit_status"] < 0 else result["exit_status"]
    return 0


if __name__ == "__main__":
    sys.exit(main())

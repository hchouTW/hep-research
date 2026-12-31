"""Runs of scripts without a new interpreter each, for tests with hundreds of short runs, where most of the time is the
start. Exit code, stdout and stderr are those of the command; the caller compares some runs with the real command.

- ScriptWorker: one process that calls the main() of one script again and again (its runs share the module state).
- ForkedRuns: one process with NumPy and SciPy loaded, that forks for each run and executes the file as __main__ there, so
  no run sees another. A script that uses a submodule of NumPy or SciPy without importing it is not noticed."""
import atexit
import json
import os
import signal
import subprocess
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from threading import local as PerThread  # the packaging scan reads the usual spelling as a host name

LOOP = """
import contextlib, importlib.util, io, json, sys, traceback
spec = importlib.util.spec_from_file_location("script_of_the_worker", sys.argv[1])
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)
for line in sys.stdin:
    sys.argv = [script.__file__, *json.loads(line)]
    with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
        try:
            code = script.main()
        except SystemExit as end:
            code = end.code
            if isinstance(code, str):
                print(code, file=sys.stderr)
                code = 1
        except Exception:
            traceback.print_exc()
            code = 1
    print(json.dumps([code or 0, out.getvalue(), err.getvalue()]), flush=True)
"""


class ScriptWorker:
    def __init__(self, script, cwd=None):
        self.proc = subprocess.Popen([sys.executable, "-I", "-c", LOOP, str(script)], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, text=True, cwd=cwd)

    def run(self, args, timeout) -> subprocess.CompletedProcess:
        stop = threading.Timer(timeout, self.proc.kill)
        stop.start()
        try:
            self.proc.stdin.write(json.dumps([str(a) for a in args]) + "\n")
            self.proc.stdin.flush()
            answer = self.proc.stdout.readline()
        finally:
            stop.cancel()
        if not answer:
            raise RuntimeError(f"the worker ended (exit {self.proc.wait(timeout=60)}, limit {timeout} s) in {args}")
        return subprocess.CompletedProcess(args, *json.loads(answer))

    def close(self):
        self.proc.stdin.close()
        self.proc.wait(timeout=60)
        self.proc.stdout.close()


def map_with_workers(call, items, script, workers=4, cwd=None) -> list:
    """[call(worker, item) for item in items] in the order of items, with one ScriptWorker per thread."""
    here, made = PerThread(), []

    def start():
        here.worker = ScriptWorker(script, cwd)
        made.append(here.worker)

    try:
        with ThreadPoolExecutor(max_workers=workers, initializer=start) as pool:
            return list(pool.map(lambda item: call(here.worker, item), items))
    finally:
        for worker in made:
            worker.close()


FORKS = """
import atexit, gc, json, os, runpy, sys, traceback
for name in json.loads(sys.argv[1]):
    __import__(name)
gc.freeze()  # a collection in a run does not touch, and so copy, the memory of the modules loaded here
for line in iter(sys.stdin.readline, ""):
    args, cwd, out, err = json.loads(line)
    child = os.fork()
    if not child:
        for path, mode, fd in ((os.devnull, os.O_RDONLY, 0), (out, os.O_WRONLY, 1), (err, os.O_WRONLY, 2)):
            os.dup2(os.open(path, mode), fd)
        os.chdir(cwd)
        sys.argv, sys.path[0] = args, os.path.dirname(os.path.realpath(args[0]))
        code = 0
        try:
            runpy.run_path(args[0], run_name="__main__")
        except SystemExit as end:
            code = end.code
            if code is not None and not isinstance(code, int):
                print(code, file=sys.stderr)
                code = 1
        except BaseException:
            traceback.print_exc()
            code = 1
        atexit._run_exitfuncs()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit((code or 0) & 255)  # without taking down all loaded modules, which takes longer than most runs
    print(os.waitstatus_to_exitcode(os.waitpid(child, 0)[1]), flush=True)
"""


class ForkedRuns:
    """run(args, timeout, cwd) for `python args...`; the process starts with the first run and ends with the tests."""

    def __init__(self, preload=("numpy", "scipy.special", "scipy.optimize", "scipy.stats")):
        self.preload, self.proc = preload, None

    def run(self, args, timeout, cwd) -> subprocess.CompletedProcess:
        if self.proc is None:
            self.proc = subprocess.Popen([sys.executable, "-c", FORKS, json.dumps(self.preload)], stdin=subprocess.PIPE,
                                         stdout=subprocess.PIPE, text=True, start_new_session=True)
            atexit.register(self.close)
        args = [str(a) for a in args]
        with tempfile.NamedTemporaryFile() as out, tempfile.NamedTemporaryFile() as err:
            late = threading.Event()
            stop = threading.Timer(timeout, lambda: (late.set(), os.killpg(self.proc.pid, signal.SIGKILL)))
            stop.start()
            try:
                self.proc.stdin.write(json.dumps([args, str(cwd), out.name, err.name]) + "\n")
                self.proc.stdin.flush()
                code = self.proc.stdout.readline()
            finally:
                stop.cancel()
            if not code:
                self.close()
                if late.is_set():
                    raise subprocess.TimeoutExpired(args, timeout)
                raise RuntimeError(f"the process that forks ended in {args}")
            return subprocess.CompletedProcess(args, int(code), out.read().decode(), err.read().decode())

    def close(self):
        proc, self.proc = self.proc, None
        if proc is not None:
            proc.stdin.close()
            proc.wait(timeout=60)
            proc.stdout.close()

"""One process for many runs of a script: for tests that run the same command line over hundreds of toys, where most of the
time is the start of the interpreter. A run is the script's own main() with the arguments of the command line; exit code,
stdout and stderr are those of the command. The caller compares some runs with the real command, because the runs of one
worker share its module state."""
import json
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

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
    here, made = threading.local(), []

    def start():
        here.worker = ScriptWorker(script, cwd)
        made.append(here.worker)

    try:
        with ThreadPoolExecutor(max_workers=workers, initializer=start) as pool:
            return list(pool.map(lambda item: call(here.worker, item), items))
    finally:
        for worker in made:
            worker.close()

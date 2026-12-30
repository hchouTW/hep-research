"""Shared helpers of the g4sim_digi equivalence tests: build the binary from source into a temporary folder, run it on a job and bin rows,
and run core/simulation/digitize.py, the normative reference, on the same input."""
from __future__ import annotations

import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.simulation import digitize  # noqa: E402

ASSETS = ROOT / "adapters/geant4/assets"
COMPILER = shutil.which("g++") or shutil.which("clang++")
FLAGS = ("-O2", "-std=c++17", "-ffp-contract=off")
ANY_HOST_ENV = "HEP_G4SIM_DIGI_TEST_ANY_HOST"


def equivalence_runs_here() -> bool:
    """The bit-for-bit tests run on Linux x86_64, the validated host; HEP_G4SIM_DIGI_TEST_ANY_HOST=1 runs them on any host, to collect the
    evidence for another one (it does not lift the refusal of g4sim_digi there)."""
    return (platform.system(), platform.machine()) == ("Linux", "x86_64") or os.environ.get(ANY_HOST_ENV) == "1"


def source_paths(assets: Path = ASSETS) -> list:
    """The files of g4sim_digi/sources.txt, relative to adapters/geant4/assets/ (lines starting with # are comments)."""
    lines = (assets / "g4sim_digi/sources.txt").read_text(encoding="utf-8").splitlines()
    return [line for line in lines if line and not line.startswith("#")]


def source_sha256(assets: Path = ASSETS) -> str:
    """The source hash of g4sim_digi (simcal task g4sim-digi, WP1a item 2): one line "<sha256>  <path>\\n" per file of sources.txt, sorted
    by path in code-point order, concatenated with no separator; the lowercase hex SHA-256 of that text. CMakeLists.txt computes the same."""
    text = "".join(f"{hashlib.sha256((assets / path).read_bytes()).hexdigest()}  {path}\n" for path in sorted(source_paths(assets)))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def identity_defines(assets: Path = ASSETS) -> tuple:
    """The two -D definitions CMakeLists.txt passes with GCC and Clang."""
    return (f'G4SIM_DIGI_SOURCE_SHA256="{source_sha256(assets)}"', "G4SIM_DIGI_FP_CONTRACT=off")


def build(folder: Path, name: str = "g4sim_digi", defines: tuple | None = None, source: Path | None = None) -> Path:
    """g4sim_digi compiled as tests/adapters/test_g4sim_digi.py compiles it, plus -D definitions (by default the two CMake passes)."""
    program = folder / name
    source = source or ASSETS / "g4sim_digi/g4sim_digi.cc"
    defines = identity_defines() if defines is None else defines
    subprocess.run([COMPILER, *FLAGS, *(f"-D{d}" for d in defines), "-I", str(source.parent), "-I", str(ASSETS / "g4sim"), str(source),
                    "-o", str(program)], check=True, timeout=600)
    return program


def write_bins(path: Path, rows: list) -> None:
    path.write_text("".join(f"{e},{v},{b},{float(large).hex()},{float(small).hex()},{n}\n" for e, v, b, large, small, n in rows), encoding="ascii")


def from_csv(text: str) -> list:
    """C++ channel rows as digitize.digitize returns them: code -1 is None (thresholds here are never negative)."""
    out = []
    for line in text.splitlines():
        e, v, c, pe, charge, code = line.split(",")
        out.append((int(e), int(v), int(c), int(pe), digitize.from_bits(charge), None if code == "-1" else int(code)))
    return out


def exact(rows: list) -> list:
    """Rows with the charge as its hex text, so 0.0 and -0.0 and every bit count."""
    return [(*row[:4], float(row[4]).hex(), row[5]) for row in rows]


class Outcome:
    def __init__(self, code: int, rows: list | None, stderr: str, times: str | None = None):
        self.code, self.rows, self.stderr, self.times = code, rows, stderr, times


def run(program: Path, folder: Path, job: dict, rows: list, no_times: bool = False, times: bool | None = None) -> Outcome:
    """g4sim_digi on a job (as JSON, NaN allowed) and bin rows. With timing on and neither no_times nor times=False, a times file is named."""
    folder.mkdir(parents=True, exist_ok=True)
    job_path, bins, channels, times_path = folder / "job.json", folder / "bins.csv", folder / "channels.csv", folder / "times.csv"
    job_path.write_text(json.dumps(job), encoding="utf-8")
    write_bins(bins, rows)
    for path in (channels, times_path):
        path.unlink(missing_ok=True)
    if times is None:
        times = bool(job.get("timing")) and not no_times
    command = [str(program), *(["--no-times"] if no_times else []), str(job_path), str(bins), str(channels), *([str(times_path)] if times else [])]
    done = subprocess.run(command, capture_output=True, text=True, timeout=600, check=False)
    parsed = from_csv(channels.read_text(encoding="ascii")) if done.returncode == 0 else None
    text = times_path.read_text(encoding="ascii") if done.returncode == 0 and times and times_path.exists() else None
    return Outcome(done.returncode, parsed, done.stderr, text)


def reference(job: dict, rows: list):
    """('ok', channel rows, time rows) or ('raise', the exception)."""
    try:
        channel_rows, time_rows = digitize.digitize(job, rows)
    except Exception as err:  # noqa: BLE001 - any exception of the normative path is the expected outcome
        return ("raise", err)
    return ("ok", channel_rows, time_rows)


def base_job(seed: int = 7, channels: int = 4, bins: int = 8, **stage) -> dict:
    """A small analytic job without timing; the efficiencies of each bin sum to well below one."""
    names = [f"c{at}" for at in range(channels)]
    efficiencies = {str(b): [round(0.6 / channels * (1 + (b + at) % 3) / 3, 6) for at in range(channels)] for b in range(bins)}
    return {"schema": digitize.SCHEMA, "run_seed": seed, "replica": 0, "readout": "bar", "channels": names,
            "stage": {"name": "scintillation", "light_yield_per_MeV": 100.0, "resolution_scale": 0.5, **stage},
            "efficiencies": efficiencies,
            "sensor": {"name": "sensor", "gain": 1.0, "excess_noise": 0.1, "dark_rate_per_ns": 1e-4, "gate_ns": 100.0},
            "electronics": {"name": "electronics", "noise_sigma": 0.5, "threshold": 2.0, "lsb": 0.25, "bits": 12}}


def keyed(job: dict, blocks: int = digitize.TIME_BLOCKS) -> dict:
    return digitize.job_with_keys(job, blocks)

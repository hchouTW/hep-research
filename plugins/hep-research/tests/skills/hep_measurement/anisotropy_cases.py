"""Fixed command-line cases of skills/hep-measurement/scripts/anisotropy.py for the output-identity check of the
hep-statistics DOM-1 connection (tool contract and assumption ledger added; every other output byte unchanged).

`anisotropy_golden.json` holds the outputs of these cases written at FORK bf9f6f7c6, before the script was edited
(`python3 anisotropy_cases.py --script <FORK worktree>/skills/hep-measurement/scripts/anisotropy.py --write
anisotropy_golden.json`). test_anisotropy_ledger.py reruns them at HEAD. The inputs are generated from fixed seeds;
temporary paths are replaced by <TMP>. All inputs SYNTHETIC.
"""
import argparse
import json
import math
import random
import subprocess
import sys
import tempfile
from pathlib import Path

SIDEREAL_S = 86164.0905
SOLAR_S = 86400.0


def _events(path: Path, n: int, seed: int, amp: float, anti: float = 0.0, cols=("ra_deg", "dec_deg", "t_s")) -> str:
    rng = random.Random(seed)
    rows = []
    while len(rows) < n:
        ra = 360.0 * rng.random()
        if rng.random() * (1.0 + amp) > 1.0 + amp * math.cos(math.radians(ra - 40.0)):
            continue
        dec = math.degrees(math.asin(2.0 * rng.random() - 1.0))
        while True:
            t = 200.0 * SOLAR_S * rng.random()
            ph = 2.0 * math.pi * t * (2.0 / SOLAR_S - 1.0 / SIDEREAL_S)
            if rng.random() * (1.0 + anti) <= 1.0 + anti * math.cos(ph):
                break
        rows.append({"ra_deg": ra, "dec_deg": dec, "t_s": t})
    path.write_text(",".join(cols) + "\n" + "".join(",".join(repr(r[c]) for c in cols) + "\n" for r in rows),
                    encoding="utf-8")
    return str(path)


def _map(path: Path, rel) -> str:
    nb = len(rel)
    path.write_text(json.dumps({"ra_edges_deg": [i * 360.0 / nb for i in range(nb + 1)], "relative_exposure": rel}),
                    encoding="utf-8")
    return str(path)


def cases(d: Path) -> dict:
    """name -> argv (after the script path); writes the inputs into d."""
    iso = _events(d / "iso.csv", 600, 1, 0.0)
    dip = _events(d / "dip.csv", 3000, 2, 0.3)
    anti = _events(d / "anti.csv", 3000, 3, 0.0, anti=0.6)
    ra_only = _events(d / "ra.csv", 300, 4, 0.1, cols=("ra_deg",))
    flat = _map(d / "flat.json", [1.0] * 12)
    mod = _map(d / "mod.json", [1.0 + 0.4 * math.cos(2 * math.pi * (i + 0.5) / 12) for i in range(12)])
    zero = _map(d / "zero.json", [0.0] + [1.0] * 11)
    cfg = d / "exp.json"
    cfg.write_text(json.dumps({"key": "run", "start_column": "start", "duration_column": "dur",
                               "live_fraction_column": "live", "lst_at_t0_deg": 10.0, "fov_half_width_deg": 30.0,
                               "ra_bins": 12, "steps_per_sidereal_day": 288}), encoding="utf-8")
    per = d / "periods.csv"
    per.write_text("run,start,dur,live\nr1,0,86164.0905,0.9\nr2,100000,43082.04525,0.5\n", encoding="utf-8")
    dup = d / "dup.csv"
    dup.write_text("run,start,dur,live\nr1,0,1000,0.9\nr1,2000,1000,0.9\n", encoding="utf-8")
    bad_cfg = d / "bad.json"
    bad_cfg.write_text(json.dumps({"key": "run"}), encoding="utf-8")
    return {
        "iso-plain": ["harmonic", "--events", iso],
        "iso-dec-time": ["harmonic", "--events", iso, "--dec-column", "dec_deg", "--time-column", "t_s"],
        "dip-flat-map": ["harmonic", "--events", dip, "--exposure-map", flat, "--dec-column", "dec_deg"],
        "dip-mod-map": ["harmonic", "--events", dip, "--exposure-map", mod, "--time-column", "t_s", "--cl", "0.9"],
        "anti-fails": ["harmonic", "--events", anti, "--time-column", "t_s", "--spurious-alpha", "0.05"],
        "ra-only-cl50": ["harmonic", "--events", ra_only, "--cl", "0.5"],
        "ra-only-status": ["harmonic", "--events", ra_only, "--status", "no-such-status"],
        "cl-too-low": ["harmonic", "--events", ra_only, "--cl", "0.4"],
        "cl-one": ["harmonic", "--events", ra_only, "--cl", "1"],
        "alpha-bad": ["harmonic", "--events", ra_only, "--spurious-alpha", "0"],
        "zero-exposure-event": ["harmonic", "--events", dip, "--exposure-map", zero],
        "missing-column": ["harmonic", "--events", ra_only, "--dec-column", "dec_deg"],
        "missing-file": ["harmonic", "--events", str(d / "none.csv")],
        "exposure": ["exposure", "--config", str(cfg), str(per)],
        "exposure-duplicate": ["exposure", "--config", str(cfg), str(dup)],
        "exposure-bad-config": ["exposure", "--config", str(bad_cfg), str(per)],
    }


def _redact(text: str, td: str) -> str:
    """Replace the temporary folder by <TMP>, also where JSON output escapes it (a folder name with non-ASCII
    characters or backslashes, as in CI's hostile-paths leg)."""
    return text.replace(json.dumps(td)[1:-1], "<TMP>").replace(td, "<TMP>")


def run_cases(script: Path) -> dict:
    out = {}
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        for name, argv in cases(d).items():
            p = subprocess.run([sys.executable, "-B", str(script), *argv], capture_output=True, text=True,
                               timeout=600)
            out[name] = {"exit": p.returncode, "stdout": _redact(p.stdout, td), "stderr": _redact(p.stderr, td)}
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--script", required=True, type=Path)
    ap.add_argument("--write", required=True, type=Path)
    a = ap.parse_args(argv)
    a.write.write_text(json.dumps(run_cases(a.script.resolve()), indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())

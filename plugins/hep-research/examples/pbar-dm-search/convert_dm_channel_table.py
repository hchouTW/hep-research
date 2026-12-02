#!/usr/bin/env python3
"""Convert one annihilation channel of a published DM antiproton table into a dm-channel-spectrum/1 file.

cr-flux-fits P2 (maintainer consent 2026-12-01, decisions.md): the PPPC 4 DM ID table AtProduction_antiprotons.dat
(Cirelli et al., JCAP 03 (2011) 051; www.marcocirelli.net/PPPC4DMID.html) is the primary model and the CosmiXs table
Data/AtProduction-AntiP.dat (Arina et al., JCAP 03 (2024) 035; github.com/ajueid/CosmiXs) the model alternative.
Both give, per DM mass and log10 x, dN/dlog10 x per annihilation, with x = K/M_DM, K the antiproton kinetic energy
(PPPC Sec. 3, eq. for x; CosmiXs README; checked on the PPPC table: it is non-zero far below x = m_p/M_DM, which an
E/M_DM variable cannot reach). The output is the declared-file format the usine provider 0.8.0 reads
(adapters/cr-propagation/assets/usine_translate.py, dm_spectrum_nodes): format, species, x_definition 'E_k/m',
masses_gev, log10x, dN_dlog10x (one row per mass), channel, source, plus a provenance block (download URL, access date,
sha256 of the downloaded file and of the table read). The numbers are the published table's, unchanged: no smoothing,
no interpolation, no kinematic cut. The tables are not redistributed by this repository; a run declares the converted
file by its sha256.

Usage: convert_dm_channel_table.py --format pppc|cosmixs --table FILE --channel NAME --url URL --accessed DATE
       --download-sha256 HEX --out FILE.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

FORMAT = "dm-channel-spectrum/1"
SPECIES = "1H-bar"
SOURCES = {
    "pppc": "PPPC 4 DM ID, Cirelli et al., JCAP 03 (2011) 051, erratum JCAP 10 (2012) E01 (arXiv:1012.4515); "
            "antiprotons at production with electroweak corrections, dN/dlog10 x per annihilation, x = K/M_DM",
    "cosmixs": "CosmiXs, Arina et al., JCAP 03 (2024) 035 (arXiv:2312.01153); antiprotons at production, "
               "dN/dlog10 x per annihilation, x = K/M_DM",
}


def read_table(path: Path, fmt: str) -> tuple[list[str], list[list[float]]]:
    """(column names, rows of floats). PPPC: a header line of names; CosmiXs: '#DM Log10[x] dNdLog10x[<ch>] ...'."""
    lines = [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    head = lines[0].split()
    if fmt == "pppc":
        if head[:2] != ["mDM", "Log[10,x]"]:
            raise SystemExit(f"{path}: not a PPPC 4 DM ID AtProduction table (header {head[:2]})")
        names = head[2:]
    else:
        if head[:2] != ["#DM", "Log10[x]"]:
            raise SystemExit(f"{path}: not a CosmiXs AtProduction table (header {head[:2]})")
        names = []
        for h in head[2:]:
            if not (h.startswith("dNdLog10x[") and h.endswith("]")):
                raise SystemExit(f"{path}: unexpected column {h!r}")
            names.append(h[len("dNdLog10x["):-1])
    rows = []
    for ln in lines[1:]:
        parts = ln.split()
        if len(parts) != len(names) + 2:
            raise SystemExit(f"{path}: a row has {len(parts)} columns, the header {len(names) + 2}")
        rows.append([float(v) for v in parts])
    return names, rows


def convert(path: Path, fmt: str, channel: str) -> dict:
    names, rows = read_table(path, fmt)
    if channel not in names:
        raise SystemExit(f"channel {channel!r} not in the table; it has {names}")
    col = names.index(channel) + 2
    masses = sorted({r[0] for r in rows})
    grid = None
    table = []
    for m in masses:
        sub = sorted((r for r in rows if r[0] == m), key=lambda r: r[1])
        lx = [r[1] for r in sub]
        if grid is None:
            grid = lx
        elif lx != grid:
            raise SystemExit(f"mass {m}: its log10 x grid differs from the first mass's")
        vals = [r[col] for r in sub]
        if any(v < 0 or not math.isfinite(v) for v in vals):
            raise SystemExit(f"mass {m}: a negative or non-finite dN/dlog10 x")
        table.append(vals)
    if any(b <= a for a, b in zip(grid, grid[1:])):
        raise SystemExit("log10 x is not increasing")
    return {"format": FORMAT, "species": SPECIES, "x_definition": "E_k/m", "channel": channel,
            "source": SOURCES[fmt], "masses_gev": masses, "log10x": grid, "dN_dlog10x": table}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--format", choices=sorted(SOURCES), required=True)
    ap.add_argument("--table", type=Path, required=True)
    ap.add_argument("--channel", required=True)
    ap.add_argument("--url", required=True)
    ap.add_argument("--accessed", required=True, help="UTC access time of the download")
    ap.add_argument("--download-sha256", required=True, help="sha256 of the file as downloaded (zip or git blob)")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    doc = convert(a.table, a.format, a.channel)
    doc["provenance"] = {"url": a.url, "accessed": a.accessed, "download_sha256": a.download_sha256,
                         "table_file": a.table.name,
                         "table_sha256": hashlib.sha256(a.table.read_bytes()).hexdigest(),
                         "converter": "examples/pbar-dm-search/convert_dm_channel_table.py"}
    a.out.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"out": str(a.out), "sha256": hashlib.sha256(a.out.read_bytes()).hexdigest(),
                      "masses": len(doc["masses_gev"]), "log10x": len(doc["log10x"])}))
    return 0


if __name__ == "__main__":
    sys.exit(main())

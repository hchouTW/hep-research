#!/usr/bin/env python3
"""Translate a Combine counting datacard into a model-spec/1 card (binned-poisson builtin), in pure Python (INF-1).

Read: imax/jmax/kmax (numbers are checked, * accepted), the observation block (bin, observation: integer counts), the
process block (bin, process names, process ids, rate) and systematic lines of two types, both translated exactly:
  lnN kappa       (symmetric; kappa_lo/kappa_hi only when kappa_lo kappa_hi = 1): the yield times kappa^theta with a
                  unit Gaussian constraint on theta, the builtin's lognormal form with width kappa - 1. A nuisance must
                  carry the same kappa in every column it affects (the builtin keeps one width per constraint);
                  kappa < 1 becomes width 1/kappa - 1 with theta's sign flipped (exact: theta's constraint is
                  symmetric), listed in metadata.provenance.theta_sign_flipped.
  gmN N alpha     (N > 0): the yield alpha N times f with the Poisson constraint Poisson(N | N f), the builtin's
                  poisson form with width 1/sqrt(N) (the rate column must equal alpha N within 1e-6 relative).
Processes with id <= 0 are signal and scale with the POI r (Combine's name; lower bound 0, as Combine's default range
starts at 0). Refused, never approximated (exit 2, status rejected): shapes lines (shape datacards), shape/shape?/shapeN
systematics, asymmetric lnN, lnU, param, rateParam, autoMCStats, extArg, group, nuisance edit lines, a gmN with N = 0,
an observation that is not a non-negative integer, kappa <= 0 or 1, a nuisance with different kappas across columns.
The toy ensemble has no default: --ensemble names it (model-spec ensemble). Output: the card on stdout (or --out),
labeled in metadata.provenance with the datacard's sha256. The card runs on core/stats/intervals.py and every
model-spec consumer; its agreement with a hand-written binned-poisson twin is tested in tests/core/test_intervals.py.

Usage: datacard_card.py --datacard CARD.txt --ensemble KIND [--out MODEL.json]
Exit codes: 0 translated; 2 unreadable or refused datacard (status rejected). Standard library only.
Importable: read_datacard(text, ensemble) -> dict, DatacardRefused.
"""
from __future__ import annotations
if __name__ == "__main__":  # hep-research interpreter guard (tests/tools/test_python_compat.py)
    import sys as _sys
    from pathlib import Path as _Path
    _sys.dont_write_bytecode = True
    _root = str(_Path(__file__).resolve().parents[3])
    if _root not in _sys.path:
        _sys.path.insert(0, _root)
    try:
        from core.interpreter_guard import guard as _guard
    except ImportError:  # copied outside the plugin
        pass
    else:
        _guard()

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

ENSEMBLES = ("conditional-fluctuated-aux", "conditional-fixed-aux", "unconditional-prior", "plug-in")
POI = "r"
REFUSED_TYPES = {"shape", "shape?", "shapeN", "shapeN2", "shapeU", "lnU", "param", "flatParam", "rateParam",
                 "discrete", "extArg", "trG", "unif", "dFD", "dFD2", "constr"}
REFUSED_DIRECTIVES = {"shapes": "a shapes line makes this a shape datacard",
                      "autoMCStats": "autoMCStats (Barlow-Beeston-lite) needs the shape histograms",
                      "group": "nuisance groups", "nuisance": "nuisance edit lines"}
RATE_TOL = 1e-6


class DatacardRefused(ValueError):
    """A datacard this reader does not translate exactly (rejected, exit 2)."""


def _lines(text: str) -> list[list[str]]:
    out = []
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line or set(line) <= set("-="):
            continue
        out.append(line.split())
    return out


def _num(tok: str, what: str) -> float:
    try:
        v = float(tok)
    except ValueError:
        raise DatacardRefused(f"{what}: {tok!r} is not a number") from None
    if not math.isfinite(v):
        raise DatacardRefused(f"{what}: {tok!r} is not finite")
    return v


def _kappa(tok: str, name: str) -> float | None:
    if tok == "-":
        return None
    if "/" in tok:
        lo, hi = (_num(x, f"lnN {name}") for x in tok.split("/", 1))
        if lo <= 0 or hi <= 0:
            raise DatacardRefused(f"lnN {name}: kappa must be positive, got {tok}")
        if abs(lo * hi - 1.0) > 1e-12:
            raise DatacardRefused(f"lnN {name}: asymmetric kappa {tok} (Combine interpolates kappa_lo/kappa_hi "
                                  "smoothly; the builtin has no exact equivalent)")
        return hi
    k = _num(tok, f"lnN {name}")
    if k <= 0:
        raise DatacardRefused(f"lnN {name}: kappa must be positive, got {tok}")
    return k


def read_datacard(text: str, ensemble: str) -> dict:
    """The model-spec/1 card of a counting datacard (see the module docstring for what is translated or refused)."""
    if ensemble not in ENSEMBLES:
        raise DatacardRefused(f"--ensemble must be one of {list(ENSEMBLES)}")
    rows = _lines(text)
    if not rows:
        raise DatacardRefused("the datacard is empty")
    counts: dict[str, str] = {}
    obs_bins = obs = None
    proc_bins = names = ids = rates = None
    systs = []
    for row in rows:
        key = row[0]
        if key in REFUSED_DIRECTIVES:
            raise DatacardRefused(f"{key}: {REFUSED_DIRECTIVES[key]}; this reader translates counting datacards only")
        if key in ("imax", "jmax", "kmax"):
            if len(row) < 2:
                raise DatacardRefused(f"{key} needs a value")
            counts[key] = row[1]
        elif key == "bin" and obs_bins is None and obs is None:
            obs_bins = row[1:]
        elif key == "observation":
            obs = row[1:]
        elif key == "bin":
            if proc_bins is not None:
                raise DatacardRefused("more than two bin lines")
            proc_bins = row[1:]
        elif key == "process":
            if names is None:
                names = row[1:]
            elif ids is None:
                ids = row[1:]
            else:
                raise DatacardRefused("more than two process lines")
        elif key == "rate":
            rates = row[1:]
        elif len(row) >= 2 and row[1] in ("lnN", "gmN"):
            systs.append(row)
        elif len(row) >= 2 and row[1] in REFUSED_TYPES:
            raise DatacardRefused(f"systematic {key!r} of type {row[1]}: not a counting lnN/gmN systematic; refused")
        else:
            raise DatacardRefused(f"unrecognised line starting {' '.join(row[:3])!r}")
    if obs_bins is None or obs is None:
        raise DatacardRefused("the observation block (bin and observation lines) is missing")
    if None in (proc_bins, names, ids, rates):
        raise DatacardRefused("the process block (bin, process, process, rate) is incomplete")
    if len(obs_bins) != len(obs) or len(set(obs_bins)) != len(obs_bins):
        raise DatacardRefused("the observation block's bin and observation lines differ in length or repeat a bin")
    ncol = len(proc_bins)
    if not (len(names) == len(ids) == len(rates) == ncol) or ncol == 0:
        raise DatacardRefused("the process block's lines differ in length")
    n_obs = []
    for b, o in zip(obs_bins, obs):
        v = _num(o, f"observation of bin {b}")
        if v < 0 or v != int(v):
            raise DatacardRefused(f"observation of bin {b}: {o!r} is not a non-negative integer count (observation "
                                  "-1 reads a shape file)")
        n_obs.append(int(v))
    if set(proc_bins) - set(obs_bins):
        raise DatacardRefused(f"process columns name bins without an observation: {sorted(set(proc_bins) - set(obs_bins))}")
    if counts.get("imax", "*") != "*" and int(_num(counts["imax"], "imax")) != len(obs_bins):
        raise DatacardRefused(f"imax {counts['imax']} differs from the {len(obs_bins)} bins")
    procs = sorted(set(names))
    if counts.get("jmax", "*") != "*" and int(_num(counts["jmax"], "jmax")) != len(procs) - 1:
        raise DatacardRefused(f"jmax {counts['jmax']} differs from the {len(procs) - 1} processes beyond the first")
    if counts.get("kmax", "*") != "*" and int(_num(counts["kmax"], "kmax")) != len(systs):
        raise DatacardRefused(f"kmax {counts['kmax']} differs from the {len(systs)} systematic lines")
    pid = []
    for x in ids:
        v = _num(x, "process id")
        if v != int(v):
            raise DatacardRefused(f"process id {x!r} is not an integer")
        pid.append(int(v))
    rate = [_num(x, "rate") for x in rates]
    if any(r < 0 for r in rate):
        raise DatacardRefused("a rate is negative (rate -1 reads a shape file)")
    if not any(p <= 0 for p in pid):
        raise DatacardRefused("no signal process (process id <= 0)")
    mods: list[list[dict]] = [[] for _ in range(ncol)]
    constraints, params = [], [{"name": POI, "role": "poi", "init": 1.0, "lower": 0.0}]
    for k in range(ncol):
        if pid[k] <= 0:
            mods[k].append({"type": "poi", "parameter": POI})
    seen = {POI}
    flipped: list[str] = []
    for row in systs:
        name, kind = row[0], row[1]
        if name in seen:
            raise DatacardRefused(f"systematic {name!r} repeats (or is the POI name)")
        seen.add(name)
        if kind == "lnN":
            vals = row[2:]
            if len(vals) != ncol:
                raise DatacardRefused(f"lnN {name}: {len(vals)} entries for {ncol} columns")
            kap = [_kappa(v, name) for v in vals]
            used = sorted({k for k in kap if k is not None})
            if not used:
                raise DatacardRefused(f"lnN {name} affects no column")
            if used[-1] - used[0] > 1e-12 * used[-1]:
                raise DatacardRefused(f"lnN {name}: kappas {used} differ across columns (the builtin keeps one width "
                                      "per constraint; split the nuisance or use a pyhf workspace)")
            if used[0] == 1.0:
                raise DatacardRefused(f"lnN {name}: kappa 1 has no effect")
            for k, v in enumerate(kap):
                if v is not None:
                    mods[k].append({"type": "constrained-normalization", "parameter": name})
            width = used[0] - 1.0 if used[0] > 1.0 else 1.0 / used[0] - 1.0
            if used[0] < 1.0:
                flipped.append(name)
            constraints.append({"parameter": name, "form": "lognormal", "width": width})
            params.append({"name": name, "role": "nuisance", "init": 0.0})
        else:
            if len(row) < 3:
                raise DatacardRefused(f"gmN {name}: N is missing")
            n_ctrl = _num(row[2], f"gmN {name} N")
            if n_ctrl != int(n_ctrl) or n_ctrl < 0:
                raise DatacardRefused(f"gmN {name}: N {row[2]} is not a non-negative integer")
            if n_ctrl == 0:
                raise DatacardRefused(f"gmN {name}: N = 0 (the yield is fixed at 0; no Poisson constraint exists)")
            vals = row[3:]
            if len(vals) != ncol:
                raise DatacardRefused(f"gmN {name}: {len(vals)} entries for {ncol} columns")
            hit = False
            for k, v in enumerate(vals):
                if v == "-":
                    continue
                alpha = _num(v, f"gmN {name} alpha")
                if abs(rate[k] - alpha * n_ctrl) > RATE_TOL * max(1.0, abs(rate[k])):
                    raise DatacardRefused(f"gmN {name}: column {k} rate {rate[k]} differs from alpha N = "
                                          f"{alpha * n_ctrl}")
                mods[k].append({"type": "constrained-normalization", "parameter": name})
                hit = True
            if not hit:
                raise DatacardRefused(f"gmN {name} affects no column")
            constraints.append({"parameter": name, "form": "poisson", "width": 1.0 / math.sqrt(n_ctrl)})
            params.append({"name": name, "role": "nuisance", "init": 1.0, "lower": 0.0})
    channels = [{"name": b, "role": "signal-region", "observed": [n]} for b, n in zip(obs_bins, n_obs)]
    samples = [{"name": f"{names[k]}@{proc_bins[k]}", "channel": proc_bins[k], "yields": [rate[k]],
                "modifiers": mods[k]} for k in range(ncol)]
    return {"schema": "model-spec/1", "poi": POI, "ensemble": ensemble, "channels": channels, "samples": samples,
            "constraints": constraints, "parameters": params,
            "nll": {"family": "binned-poisson", "implementation": {"kind": "builtin", "ref": "binned-poisson"},
                    "constants": "theta-free-dropped", "dropped_terms": ["ln n!"]},
            "metadata": {"provenance": {"translated_from": "combine counting datacard",
                                        "datacard_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
                                        "translator": "adapters/pyhf-combine/assets/datacard_card.py",
                                        "theta_sign_flipped": flipped}}}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--datacard", required=True, help="Combine counting datacard (text)")
    ap.add_argument("--ensemble", required=True, choices=ENSEMBLES, help="toy ensemble kind of the card (no default)")
    ap.add_argument("--out", help="write the card here as well as to stdout")
    a = ap.parse_args(argv)
    try:
        text = Path(a.datacard).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        print(json.dumps({"status": "rejected", "error": f"cannot read the datacard: {exc}"}, indent=1))
        return 2
    try:
        card = read_datacard(text, a.ensemble)
    except DatacardRefused as exc:
        print(json.dumps({"status": "rejected", "error": str(exc)}, indent=1))
        return 2
    out = json.dumps(card, indent=1)
    if a.out:
        try:
            Path(a.out).write_text(out + "\n", encoding="utf-8")
        except OSError as exc:
            print(json.dumps({"status": "rejected", "error": f"cannot write --out: {exc}"}, indent=1))
            return 2
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())

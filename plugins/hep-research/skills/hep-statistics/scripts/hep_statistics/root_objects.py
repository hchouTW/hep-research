"""Readers of two ROOT objects no plugin reader covered (R9): TGraphAsymmErrors and TMatrixDSym.

Backends as in hep-computing's canonical histogram reader (check_histogram_errors.py): PyROOT, else uproot ("auto"),
or the one named; both optional (pyproject extra root-uproot); neither importable -> MissingBackend (the CLI class
"missing-dependency", exit 3). Each backend reads the stored members and hands them to one backend-neutral builder,
so both give the same dictionary:

- read_graph_asymm_errors(path, name): {"kind": "TGraphAsymmErrors", "name", "title", "x_title", "y_title", "n",
  "x", "y", "exl", "exh", "eyl", "eyh", "backend"}. "x_title"/"y_title" are the axis titles (where a TGraph keeps its
  units: SetTitle("t;x [GeV];y") stores them on the axes of its fHistogram), as stored; None when no histogram was
  stored or the title is empty (PyROOT creates an empty histogram on request, so both backends give None then). Low
  and high errors stay separate (never averaged or merged); "symmetric_y_points" only counts the points where
  eyl == eyh exactly. A TGraph or TGraphErrors is refused (it has no asymmetric errors; read it
  as what it is), as are negative or non-finite errors and arrays shorter than fNpoints.
- read_matrix_sym(path, name): {"kind": "TMatrixDSym", "name", "n", "row_lwb", "matrix", "backend"}. ROOT's
  TMatrixTSym streamer writes only the upper triangle, row by row with the diagonal (n(n+1)/2 elements; uproot reads
  fElements with that length, uproot/models/TMatrixT.py), and copies it to the lower triangle on read: the uproot
  path expands that packed triangle; PyROOT gives the full matrix element by element. Any other element count is
  refused. A file therefore always gives an exactly symmetric matrix; a full n x n element list (an in-memory or
  stand-in object) whose two triangles differ is refused, never symmetrized. A float matrix (TMatrixFSym) or a
  general TMatrixD is refused with its class name.
Errors: ReaderError (bad input, exit-2 class), MissingBackend (exit-3 class). Values are copied as stored (float()).
"""
from __future__ import annotations

import math
from pathlib import Path

INSTALL = ("install uproot (pip install uproot awkward; the pyproject extra root-uproot) or use a Python with PyROOT "
           "(skills/hep-computing/scripts/find_python.py finds one)")
GRAPH_CLASS = "TGraphAsymmErrors"
MATRIX_CLASSES = ("TMatrixTSym<double>", "TMatrixDSym")


class ReaderError(ValueError):
    """Bad or unreadable input (exit-2 class, status rejected)."""


class MissingBackend(RuntimeError):
    """No backend importable (exit-3 class, status missing-dependency)."""


def _floats(values, what: str, n: int) -> list[float]:
    out = [float(v) for v in list(values)[:n]]
    if len(out) != n:
        raise ReaderError(f"{what}: {len(out)} stored values for {n} points")
    if not all(math.isfinite(v) for v in out):
        raise ReaderError(f"{what}: non-finite values")
    return out


def graph_from_members(classname: str, name: str, title: str, n: int, x, y, exl, exh, eyl, eyh,
                       backend: str, x_title=None, y_title=None) -> dict:
    """The backend-neutral TGraphAsymmErrors dictionary (module docstring)."""
    if classname != GRAPH_CLASS:
        raise ReaderError(f"{name!r} is a {classname}, not a {GRAPH_CLASS}: this reader keeps asymmetric errors only")
    n = int(n)
    if n < 0:
        raise ReaderError(f"{name!r}: negative point count")
    out = {"kind": GRAPH_CLASS, "name": name, "title": title, "x_title": str(x_title) if x_title else None,
           "y_title": str(y_title) if y_title else None, "n": n, "x": _floats(x, "x", n),
           "y": _floats(y, "y", n)}
    for key, values in (("exl", exl), ("exh", exh), ("eyl", eyl), ("eyh", eyh)):
        out[key] = _floats(values, key, n)
        if any(v < 0 for v in out[key]):
            raise ReaderError(f"{name!r}: negative {key} (errors are stored as magnitudes)")
    out["symmetric_y_points"] = sum(1 for lo, hi in zip(out["eyl"], out["eyh"]) if lo == hi)
    out["backend"] = backend
    return out


def matrix_from_members(classname: str, name: str, nrows: int, ncols: int, row_lwb: int, elements,
                        backend: str) -> dict:
    """The backend-neutral TMatrixDSym dictionary (module docstring)."""
    if classname not in MATRIX_CLASSES:
        raise ReaderError(f"{name!r} is a {classname}, not a TMatrixDSym (TMatrixTSym<double>)")
    n = int(nrows)
    if n != int(ncols) or n < 1:
        raise ReaderError(f"{name!r}: {nrows} x {ncols} is not a square matrix")
    flat = [float(v) for v in elements]
    packed = n * (n + 1) // 2
    if len(flat) not in (packed, n * n):
        raise ReaderError(f"{name!r}: {len(flat)} stored elements for a {n} x {n} symmetric matrix (expected the "
                          f"packed upper triangle, {packed}, or the full {n * n})")
    if not all(math.isfinite(v) for v in flat):
        raise ReaderError(f"{name!r}: non-finite elements")
    if len(flat) == packed and packed != n * n:
        rows = [[0.0] * n for _ in range(n)]
        k = 0
        for i in range(n):          # row-major upper triangle, diagonal included (the TMatrixTSym streamer)
            for j in range(i, n):
                rows[i][j] = rows[j][i] = flat[k]
                k += 1
    else:
        rows = [flat[i * n:(i + 1) * n] for i in range(n)]
    bad = [(i, j) for i in range(n) for j in range(i + 1, n) if rows[i][j] != rows[j][i]]
    if bad:
        i, j = bad[0]
        raise ReaderError(f"{name!r}: stored elements are not symmetric ({len(bad)} pairs, first ({i}, {j}): "
                          f"{rows[i][j]!r} vs {rows[j][i]!r}); nothing is symmetrized")
    return {"kind": "TMatrixDSym", "name": name, "n": n, "row_lwb": int(row_lwb), "matrix": rows, "backend": backend}


def from_uproot_object(stored, name: str) -> dict:
    """An object read by uproot (members by their ROOT names)."""
    classname = getattr(stored, "classname", type(stored).__name__)
    if classname == GRAPH_CLASS:
        title = stored.member("fTitle") if _has(stored, "fTitle") else ""
        hist = stored.member("fHistogram") if _has(stored, "fHistogram") else None
        axis = lambda key: hist.member(key).member("fTitle") if hist is not None else None  # noqa: E731
        return graph_from_members(classname, name, str(title), stored.member("fNpoints"), stored.member("fX"),
                                  stored.member("fY"), stored.member("fEXlow"), stored.member("fEXhigh"),
                                  stored.member("fEYlow"), stored.member("fEYhigh"), "uproot",
                                  axis("fXaxis"), axis("fYaxis"))
    if classname.startswith("TMatrixTSym") or classname in MATRIX_CLASSES:
        return matrix_from_members(classname, name, stored.member("fNrows"), stored.member("fNcols"),
                                   stored.member("fRowLwb"), stored.member("fElements"), "uproot")
    raise ReaderError(f"{name!r} is a {classname}")


def _has(stored, member: str) -> bool:
    try:
        stored.member(member)
        return True
    except Exception:  # noqa: BLE001 - uproot raises its own KeyInFileError type for an absent member
        return False


def from_pyroot_object(stored, name: str) -> dict:
    """An object read by PyROOT."""
    classname = stored.ClassName()
    if classname == GRAPH_CLASS:
        n = stored.GetN()
        get = lambda arr: [arr[i] for i in range(n)] if n else []  # noqa: E731 - ROOT returns a raw buffer
        hist = stored.GetHistogram()
        titles = (hist.GetXaxis().GetTitle(), hist.GetYaxis().GetTitle()) if hist else (None, None)
        return graph_from_members(classname, name, str(stored.GetTitle()), n, get(stored.GetX()), get(stored.GetY()),
                                  get(stored.GetEXlow()), get(stored.GetEXhigh()), get(stored.GetEYlow()),
                                  get(stored.GetEYhigh()), "pyroot", *titles)
    if classname in MATRIX_CLASSES or classname.startswith("TMatrix"):
        nrows, ncols, lwb = stored.GetNrows(), stored.GetNcols(), stored.GetRowLwb()
        elements = [stored(lwb + i, stored.GetColLwb() + j) for i in range(nrows) for j in range(ncols)]
        return matrix_from_members(classname, name, nrows, ncols, lwb, elements, "pyroot")
    raise ReaderError(f"{name!r} is a {classname}")


def _read_uproot(path: Path, name: str) -> dict:
    try:
        import uproot
    except ImportError as exc:
        raise MissingBackend(f"uproot is not installed ({exc}); {INSTALL}") from exc
    try:
        f = uproot.open(path)
    except Exception as exc:  # noqa: BLE001 - uproot raises many types for a file that is not ROOT
        raise ReaderError(f"{path}: not readable by uproot ({exc})") from exc
    with f:
        if name not in f:
            raise ReaderError(f"{path}: no object {name!r}")
        return from_uproot_object(f[name], name)


def _read_pyroot(path: Path, name: str) -> dict:
    try:
        import ROOT  # noqa: N811 (PyROOT)
    except ImportError as exc:
        raise MissingBackend(f"PyROOT is not importable ({exc}); {INSTALL}") from exc
    f = ROOT.TFile.Open(str(path))
    if not f or f.IsZombie():
        raise ReaderError(f"{path}: not readable by ROOT")
    try:
        stored = f.Get(name)
        if not stored:
            raise ReaderError(f"{path}: no object {name!r}")
        return from_pyroot_object(stored, name)
    finally:
        f.Close()


def _read(path, name: str, backend: str) -> dict:
    path = Path(path)
    if not path.is_file():
        raise ReaderError(f"no such file: {path}")
    if backend not in ("auto", "pyroot", "uproot"):
        raise ReaderError("backend must be auto, pyroot or uproot")
    order = ("pyroot", "uproot") if backend == "auto" else (backend,)
    missing = []
    for b in order:
        try:
            return (_read_pyroot if b == "pyroot" else _read_uproot)(path, name)
        except MissingBackend as exc:
            missing.append(str(exc))
    raise MissingBackend("; ".join(missing))


def read_graph_asymm_errors(path, name: str, backend: str = "auto") -> dict:
    out = _read(path, name, backend)
    if out["kind"] != GRAPH_CLASS:
        raise ReaderError(f"{name!r} is a {out['kind']}, not a {GRAPH_CLASS}")
    return out


def read_matrix_sym(path, name: str, backend: str = "auto") -> dict:
    out = _read(path, name, backend)
    if out["kind"] != "TMatrixDSym":
        raise ReaderError(f"{name!r} is a {out['kind']}, not a TMatrixDSym")
    return out


__all__ = ["MissingBackend", "ReaderError", "from_pyroot_object", "from_uproot_object", "graph_from_members",
           "matrix_from_members", "read_graph_asymm_errors", "read_matrix_sym"]

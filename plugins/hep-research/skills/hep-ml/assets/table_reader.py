"""Shared table reader of hep-ml: CSV and .npz tables as arrays, only the needed columns, in chunks if wanted.

  table_columns(path)                          the column names, in file order
  read_table(path, columns, as_stored=...)     {column: NumPy array}, every array with one entry (or row) per table row
  iter_table(path, columns, ..., chunk_rows=N) the same in consecutive chunks of at most N rows
  read_cells(path, columns)                    {column: list of values as stored}; for CSV standard library only

Columns named in as_stored (ids, event numbers, groups, class names) come back as stored and never pass through float:
a CSV cell stays the text of the file ("007", "9007199254740993"), a text array stays text, an integer array keeps its
integer type and its last digit, a float array stays float. A name in as_stored that the table lacks is refused like
any other. Every other column is numeric and comes back in `dtype` (default float64); a cell that is no number is
refused with its column and row. "nan" and "inf" are numbers here: the caller decides about non-finite values.

Nothing is repaired or dropped: a CSV row with too many or too few cells, a repeated or empty column name, a column
that is missing and an .npz array that needs pickle, has no rows axis or another length are refused. Blank CSV lines are no
rows. A table without rows gives empty arrays.

Formats: .csv (header row, UTF-8, also with a byte-order mark) and .npz (one array per column, first axis = rows; an
array may have more axes, for example rows x particles). iter_table reads CSV as a stream; an .npz array is loaded
whole, column by column, and handed out in slices. Any other suffix raises TableError. tree names the tree of a ROOT
file and is refused for the formats above.
Errors: TableError (bad input, exit 2 in a script) and MissingDependency (a package is missing, exit 3).
"""
from __future__ import annotations

import csv
from pathlib import Path

FORMATS = (".csv", ".npz")
INSTALL = {"numpy": "pip install 'numpy>=2.4,<3'"}


class TableError(ValueError):
    """The table cannot be read as asked: exit 2 in a script."""


class MissingDependency(ImportError):
    """A package this format needs is not installed: exit 3 in a script. `package` and `install` name the remedy."""

    def __init__(self, package: str):
        self.package, self.install = package, INSTALL[package]
        super().__init__(f"{package} is not installed; {self.install}")


def _numpy():
    try:
        import numpy
    except ImportError as exc:
        raise MissingDependency("numpy") from exc
    return numpy


def _table_format(path, tree=None) -> str:
    suffix = Path(path).suffix.lower()
    if suffix not in FORMATS:
        raise TableError(f"{path}: unsupported table format {suffix!r} (supported: {', '.join(FORMATS)})")
    if tree is not None:
        raise TableError(f"{path}: tree={tree!r} applies to ROOT files only")
    return suffix


def _select(path, header, columns) -> list[str]:
    """The wanted columns, each once; all of the table's without a list."""
    if columns is None:
        return list(header)
    wanted = list(dict.fromkeys([columns] if isinstance(columns, str) else columns))
    missing = [c for c in wanted if c not in header]
    if missing:
        raise TableError(f"{path}: column(s) {missing} not found (the table has {list(header)})")
    return wanted


# ---------------------------------------------------------------- CSV

def _csv_chunks(path, columns, chunk_rows):
    """Yield (row number of the first row, {column: list of cells}); at least one chunk, also without rows."""
    try:
        with open(path, newline="", encoding="utf-8-sig") as handle:
            reader = csv.reader(handle, strict=True)
            header = next(reader, None)
            if not header:
                raise TableError(f"{path}: no header row")
            if len(set(header)) != len(header) or "" in header:
                raise TableError(f"{path}: empty or repeated column names in the header {header}")
            wanted = _select(path, header, columns)
            places = [header.index(c) for c in wanted]
            first, count, cells = 0, 0, [[] for _ in wanted]
            for row in reader:
                if not row:
                    continue
                if len(row) != len(header):
                    raise TableError(f"{path}: row {first + count + 1} has {len(row)} cells, the header {len(header)}")
                for column, place in zip(cells, places):
                    column.append(row[place])
                count += 1
                if count == chunk_rows:
                    yield first, dict(zip(wanted, cells))
                    first, count, cells = first + count, 0, [[] for _ in wanted]
            if count or first == 0:
                yield first, dict(zip(wanted, cells))
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        raise TableError(f"cannot read {path}: {exc}") from exc


def _numbers(np, path, name, cells, first, dtype):
    try:
        return np.array([float(c) for c in cells], dtype=dtype)
    except ValueError:
        for i, cell in enumerate(cells):
            try:
                float(cell)
            except ValueError:
                raise TableError(f"{path}: column {name!r}, row {first + i + 1}: {cell!r} is not a number") from None
        raise


# ---------------------------------------------------------------- npz

def _open_npz(np, path):
    try:
        archive = np.load(path, allow_pickle=False)
    except (OSError, ValueError, EOFError) as exc:
        raise TableError(f"cannot read {path}: {exc}") from exc
    if not hasattr(archive, "files"):
        raise TableError(f"cannot read {path}: not an .npz archive")
    return archive


def _npz_arrays(np, path, columns) -> dict:
    with _open_npz(np, path) as archive:
        arrays = {}
        for name in _select(path, archive.files, columns):
            try:
                arrays[name] = archive[name]
            except (OSError, ValueError, EOFError) as exc:
                raise TableError(f"cannot read column {name!r} of {path}: {exc}") from exc
            if arrays[name].ndim == 0:
                raise TableError(f"{path}: column {name!r} is a single value, not one entry per row")
    lengths = {name: len(a) for name, a in arrays.items()}
    if len(set(lengths.values())) > 1:
        raise TableError(f"{path}: columns of different length {lengths}")
    return {name: _decoded(np, path, name, a) if a.dtype.kind == "S" else a for name, a in arrays.items()}


def _decoded(np, path, name, array):
    try:
        return np.char.decode(array, "utf-8")
    except UnicodeDecodeError as exc:
        raise TableError(f"{path}: column {name!r} holds bytes that are not UTF-8: {exc}") from exc


def _stored_array(path, name, array):
    if array.dtype.kind not in "iufUb":
        raise TableError(f"{path}: column {name!r} has the type {array.dtype}; need text, integers or floats")
    return array


def _numeric_array(np, path, name, array, dtype):
    if array.dtype.kind not in "iufb":
        raise TableError(f"{path}: column {name!r} has the type {array.dtype}, not numbers (name it in as_stored "
                         "to get it as stored)")
    return array.astype(dtype, copy=False)


# ---------------------------------------------------------------- interface

def table_columns(path, *, tree: str | None = None) -> list[str]:
    """The column names in file order, without reading the rows."""
    if _table_format(path, tree) == ".csv":
        chunks = _csv_chunks(path, None, 1)
        try:
            return list(next(chunks)[1])
        finally:
            chunks.close()
    np = _numpy()
    with _open_npz(np, path) as archive:
        return list(archive.files)


def read_cells(path, columns=None, *, tree: str | None = None) -> dict[str, list]:
    """Every wanted column as a list of its values as stored: text for CSV, text, int, float or bool for .npz."""
    if _table_format(path, tree) == ".csv":
        return next(_csv_chunks(path, columns, None))[1]
    return {name: _stored_array(path, name, a).tolist() for name, a in _npz_arrays(_numpy(), path, columns).items()}


def iter_table(path, columns=None, *, as_stored=(), dtype="float64", chunk_rows: int | None = 100_000,
               tree: str | None = None):
    """Yield {column: array} for consecutive chunks of at most chunk_rows rows (None: one chunk). The first chunk
    comes also for a table without rows, so that its columns are known."""
    if chunk_rows is not None and (isinstance(chunk_rows, bool) or not isinstance(chunk_rows, int) or chunk_rows < 1):
        raise TableError("chunk_rows must be a positive integer or None")
    kind, np = _table_format(path, tree), _numpy()
    stored = {as_stored} if isinstance(as_stored, str) else set(as_stored)
    absent = sorted(stored - set(table_columns(path, tree=tree)))
    if absent:
        raise TableError(f"{path}: column(s) {absent} not found")
    if kind == ".csv":
        for first, cells in _csv_chunks(path, columns, chunk_rows):
            yield {name: np.array(c, dtype=np.str_) if name in stored else _numbers(np, path, name, c, first, dtype)
                   for name, c in cells.items()}
        return
    arrays = {name: _stored_array(path, name, a) if name in stored else _numeric_array(np, path, name, a, dtype)
              for name, a in _npz_arrays(np, path, columns).items()}
    rows = len(next(iter(arrays.values()))) if arrays else 0
    step = chunk_rows or max(rows, 1)
    for start in range(0, max(rows, 1), step):
        yield {name: a[start:start + step] for name, a in arrays.items()}


def read_table(path, columns=None, *, as_stored=(), dtype="float64", tree: str | None = None) -> dict:
    """The whole table: {column: array}. columns: the wanted ones (default all), in the order of the result."""
    return next(iter_table(path, columns, as_stored=as_stored, dtype=dtype, chunk_rows=None, tree=tree))

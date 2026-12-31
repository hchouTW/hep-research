"""Shared table reader of hep-ml: CSV, .npz, Parquet and ROOT tables as arrays, only the needed columns, in chunks.

  table_columns(path)                          the column names, in file order
  read_table(path, columns, as_stored=...)     {column: NumPy array}, every array with one entry (or row) per table row
  iter_table(path, columns, ..., chunk_rows=N) the same in consecutive chunks of at most N rows
  read_cells(path, columns)                    {column: list of values as stored}; for CSV standard library only
  leaf_names(path, header, names)              {name: its column}, where the short name of a ROOT leaf is one, too
  late_fields(path, tree, names)               the fields of an RNTuple that were added after its first rows
  parquet_batches(path, names, rows)           the record batches of a Parquet file or folder, for a caller with a conversion of its own
  sentinel_forms(declared), is_sentinel(values, sentinels)    which numbers stand for a declared "no value"; one rule for all tools
  varying(values)                              whether the values of a column differ by more than rounding; one rule for constant columns
  signal_mask(labels, signal_label)            which events are signal; one rule for the trainer and the search
  signal_spellings(labels, mask)               a warning when the signal is written in several ways, else None
  signal_look_alikes(labels, mask, signal_label)  a warning when a background label differs from signal_label only by capitals, else None

Columns named in as_stored (ids, event numbers, groups, class names) come back as stored and never pass through float:
a CSV cell stays the text of the file ("007", "9007199254740993"), a text array stays text, an integer array keeps its
integer type and its last digit, a float array stays float. A name in as_stored that the table lacks is refused like
any other. Every other column is numeric and comes back in `dtype` (default float64), a float or an integer type; a cell
that is no number is refused with its column and row. An integer type is read exactly: 1.7, "nan" and a number outside
the type are refused. "nan" and "inf" are numbers here: the caller decides about non-finite values.

Nothing is repaired or dropped: a CSV row with too many or too few cells, a repeated column name, a column
that is missing and an .npz array that needs pickle, has no rows axis or another length are refused. A blank CSV
line is refused, except after the last row of a table with several columns. There is no comment syntax: a line that starts
with "#" is the header or a row like any other. A table without rows gives empty arrays. CSV columns without a name (the
index column of pandas, a comma at the end of the header) are left out: they are not listed, converted or available by name,
but their cells count.

Formats: .csv (header row, UTF-8, also with a byte-order mark) and .npz (one array per column, first axis = rows; an
array may have more axes, for example rows x particles); .parquet (package pyarrow) and .root (package uproot; a TTree
or an RNTuple, the leaves of a split branch as "branch/leaf"). A folder with the suffix .parquet is one table: its parts in the order of
pyarrow, hive partitions as columns; a part with rows that lacks a wanted column, or stores it in a type that loses values in the type of the first part, is refused, and so is a link to a missing file. A leaf is also found by its last part
alone when no other leaf has it; the result has the name that was asked for. A ROOT branch with fewer entries than the
tree is refused: it was made after the first events, and its values would stand beside the wrong ones. iter_table reads CSV, Parquet and ROOT as a stream; an
.npz array is loaded whole, column by column, and handed out in slices. Any other suffix
(.txt, .dat, none) is read as CSV, and a file that is no text is refused. tree names the
tree of a ROOT file, needed when the file has several, and is refused for the other formats.

List columns (Parquet, ROOT; also of fixed length) come back as an object array with one array per row, not padded.
Nulls (Parquet, RNTuple): None in read_cells; NaN in a float type; refused with column and row in as_stored and in an
integer type, unless iter_table is given the column in nulls_allowed: a missing group is then "" or NaN. Text with a NUL character is refused, because an array would lose it at the end. A row without a list (null, not an empty list) is refused outside read_cells. Dates, decimals, records and
lists of lists are refused.
Errors: TableError (bad input, exit 2 in a script) and MissingDependency (a package is missing, exit 3).
"""
from __future__ import annotations

import csv
import os
import zipfile
import zlib
from contextlib import contextmanager, suppress
from pathlib import Path
from typing import Any, NamedTuple

FORMATS = (".csv", ".npz", ".parquet", ".root")
NO_TEXT = "it is no text in UTF-8; every file with a suffix other than .npz, .parquet and .root is read as CSV"
_COLUMNAR = (".parquet", ".root")
_TREES = ("TTree", "TNtuple", "TNtupleD", "ROOT::RNTuple")
# what NumPy and zipfile raise for a file that is no archive, cut, corrupted, encrypted or packed in an unknown way
_DAMAGED = (OSError, ValueError, EOFError, zipfile.BadZipFile, zlib.error, NotImplementedError, RuntimeError)
INSTALL = {"numpy": "pip install 'numpy>=2.4,<3'", "pyarrow": "pip install 'pyarrow>=20'",
           "uproot": "pip install 'uproot>=5.7,<6' 'awkward>=2.14,<3'"}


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
    """One of FORMATS; every other suffix is a CSV file, as the tools of this skill always read it."""
    suffix = Path(path).suffix.lower()
    if suffix not in FORMATS:
        suffix = ".csv"
    if tree is not None and suffix != ".root":
        raise TableError(f"{path}: tree={tree!r} applies to ROOT files only")
    return suffix


def _check_names(path, header) -> None:
    if len(set(header)) != len(header) or "" in header:
        raise TableError(f"{path}: empty or repeated column names in the header {list(header)}")


def _select(path, header, columns) -> list[str]:
    """The wanted columns, each once; all of the table's without a list."""
    if columns is None:
        return list(header)
    wanted = list(dict.fromkeys([columns] if isinstance(columns, str) else columns))
    missing = [c for c in wanted if c not in header]
    if missing:
        raise TableError(f"{path}: column(s) {missing} not found (the table has {list(header)})")
    return wanted


def leaf_names(path, header, names) -> dict[str, str]:
    """{wanted column: its name in header}. The leaves of a split branch are "branch/leaf" there; the last part alone will do when
    only one leaf has it, as in the names that ROOT shows for a branch without a dot at its end. An absent name is left out."""
    leaves = {}
    for name in names:
        found = [name] if name in header else [full for full in header if full.rpartition("/")[2] == name]
        if len(found) > 1:
            raise TableError(f"{path}: column {name!r} is ambiguous; write one of {found}")
        if found:
            leaves[name] = found[0]
    return leaves


# ---------------------------------------------------------------- sentinels

def sentinel_forms(declared) -> list[float]:
    """The numbers that stand for a declared sentinel: itself; its value in single precision, if that is the same number up to rounding (1e39 would
    become infinity, 1e-50 zero); and for a single-precision number with a fraction, -999.0999755859375, its short decimal form, -999.1."""
    np = _numpy()
    value = float(declared)
    with np.errstate(over="ignore", under="ignore"):
        single = np.float32(value)
    if not abs(float(single) - value) <= 2.0 ** -24 * abs(value):
        return [value]
    other = float(str(single)) if float(single) == value and not value.is_integer() else float(single)
    return [value] if other == value else [value, other]


def is_sentinel(values, sentinels):
    """Where values equal one of the sentinels, in one of its forms."""
    return _numpy().isin(values, [form for s in sentinels for form in sentinel_forms(s)])


# ---------------------------------------------------------------- CSV

def varying(values):
    """For every column (first axis: rows) whether its values differ by more than the rounding of a double. The standard deviation of equal
    numbers cannot tell: it is 0 or a rounding error, 1e-15 of their size for 1,000 rows and 1e-11 for a million, depending on their last
    digit and the processor.

    Limits. In a column of floats a range below 1e-14 of the largest value counts as constant, so a real variation as small as that is lost:
    times in ns since 1970 (1.8e18) that lie within 0.02 ms. Subtract an offset first. Integers are compared exactly. A range below 1e-150
    counts as constant too, because its square, and with it the standard deviation, can underflow to 0. Values that are equal only up to
    single precision, or a sum minus its parts, differ by more than this and count as varying."""
    np = _numpy()
    low, high = values.min(axis=0), values.max(axis=0)
    if values.dtype.kind in "biu":
        return low != high
    low, high = np.asarray(low, dtype=float), np.asarray(high, dtype=float)
    return high - low > np.maximum(1e-14 * np.maximum(np.abs(low), np.abs(high)), 1e-150)


def _label_value(label):
    """(text, number or None) of a class label. Integers stay exact."""
    text = str(label).strip()
    if isinstance(label, (bool, int, float)):
        return text, label
    for kind in (int, float):
        with suppress(ValueError):
            return text, kind("" if "_" in text else text)  # Python reads 1_0 as 10
    return text, None


def signal_mask(labels, signal_label) -> list[bool]:
    """A label is signal when its text is that of signal_label, without blanks at the ends, or when both are numbers of one value: 1, 1.0,
    "1.0" and "01" are one class. A label that is empty, null or NaN names no class: it is refused with its row, not taken as background."""
    wanted, value = _label_value(signal_label)
    if not isinstance(signal_label, (bool, int, float, str)) or not wanted or value != value:
        raise TableError("signal_label must be a number or a text")
    labels = labels.tolist() if hasattr(labels, "tolist") else list(labels)
    known = {}
    for label in set(labels):
        text, number = _label_value(label)
        known[label] = None if label is None or not text or number != number else text == wanted or (number is not None and number == value)
    mask = [known[label] for label in labels]
    if None in mask:
        raise TableError(f"{mask.count(None)} event(s) have an empty label, first in row {mask.index(None) + 1} of the events: such an event is "
                         "neither signal nor background; remove it or give it a class")
    return mask


def signal_spellings(labels, mask) -> str | None:
    """A warning when labels of different texts ("1" and "01") count as signal, because their values are equal. mask is that of signal_mask."""
    labels = labels.tolist() if hasattr(labels, "tolist") else labels
    texts = sorted({str(label).strip() for label, signal in zip(labels, mask) if signal})
    if len(texts) < 2:
        return None
    return (f"{len(texts)} ways to write the label count as signal, because they are one number: {', '.join(map(repr, texts[:10]))}"
            f"{', ...' if len(texts) > 10 else ''}. If they are codes of different classes, give the classes names that are no numbers")


def signal_look_alikes(labels, mask, signal_label) -> str | None:
    """A warning when labels that count as background are signal_label in other upper or lower case ("Sig" beside "sig"). mask is that of signal_mask."""
    wanted = str(signal_label).strip()
    labels = labels.tolist() if hasattr(labels, "tolist") else labels
    near = [text for label, signal in zip(labels, mask) if not signal and (text := str(label).strip()).casefold() == wanted.casefold()]
    if not near:
        return None
    texts = sorted(set(near))
    return (f"{len(near)} event(s) count as background, although their label differs from signal_label {wanted!r} only by upper and lower case: "
            f"{', '.join(map(repr, texts[:10]))}{', ...' if len(texts) > 10 else ''}. If they are signal, write one label for all")


def _csv_chunks(path, columns, chunk_rows):
    """Yield (row number of the first row, {column: list of cells}); at least one chunk, also without rows."""
    try:
        with open(path, newline="", encoding="utf-8-sig") as handle:
            reader = csv.reader(handle, strict=True)
            header = next(reader, None)
            if not header:
                raise TableError(f"{path}: no header row")
            if any("\0" in name for name in header):
                raise TableError(f"cannot read {path}: {NO_TEXT}")
            named = [name for name in header if name]  # an index column or a comma at the end has no name
            if not named:
                raise TableError(f"{path}: no named column in the header")
            _check_names(path, named)
            wanted = _select(path, named, columns)
            places = [header.index(c) for c in wanted]
            first, count, cells, blank = 0, 0, [[] for _ in wanted], None
            for row in reader:
                if not row:
                    blank = blank or reader.line_num
                    if len(header) > 1:
                        continue
                if blank:
                    raise TableError(f"{path}: blank line {blank}; remove it, or write an empty cell as \"\"")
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
    except UnicodeDecodeError as exc:
        raise TableError(f"cannot read {path}: {NO_TEXT} ({exc})") from exc
    except (OSError, csv.Error) as exc:
        raise TableError(f"cannot read {path}: {exc}") from exc


def _whole(cell) -> int:
    """The integer a cell or number states; ValueError when it is none or a float too large to name one."""
    try:
        if isinstance(cell, (str, int)):
            return int(cell)
    except ValueError:
        pass
    number = float(cell)
    if not number.is_integer() or abs(number) >= 2 ** 53:
        raise ValueError
    return int(number)


def _numbers(np, path, name, cells, first, dtype):
    """The array of a list of cells or numbers; TableError names the first one that does not fit the type."""
    whole = dtype.kind in "iu"
    limits = np.iinfo(dtype) if whole else None

    def number(cell):
        value = _whole(cell) if whole else float(cell)
        if whole and not limits.min <= value <= limits.max:
            raise ValueError
        return value
    try:
        return np.array([number(c) for c in cells], dtype=dtype)
    except ValueError:
        for i, cell in enumerate(cells):
            try:
                number(cell)
            except ValueError:
                wanted = f"a whole number of type {dtype}" if whole else "a number"
                raise TableError(f"{path}: column {name!r}, row {first + i + 1}: {cell!r} is not {wanted}") from None
        raise


# ---------------------------------------------------------------- npz

def _open_npz(np, path):
    try:
        archive = np.load(path, allow_pickle=False)
    except _DAMAGED as exc:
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
            except _DAMAGED as exc:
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


def _text_array(np, path, name, cells):
    """The texts as an array. NumPy drops a NUL at the end of a text, so that two ids could become one."""
    if any("\0" in cell for cell in cells):
        raise TableError(f"{path}: column {name!r} has a text with a NUL character")
    return np.array(cells, dtype=np.str_)


def _numeric_array(np, path, name, array, dtype, row_of=int):
    """The array in dtype. row_of gives the table row (from 0) of an index of the first axis, for the message."""
    if array.dtype.kind not in "iufb":
        raise TableError(f"{path}: column {name!r} has the type {array.dtype}, not numbers (name it in as_stored "
                         "to get it as stored)")
    if dtype.kind in "iu" and array.dtype.kind != "b" and array.dtype != dtype:
        limits = np.iinfo(dtype)
        fits = (array >= limits.min) & (array <= limits.max)  # false for nan
        if array.dtype.kind == "f":
            fits &= (np.abs(array) < 2.0 ** 53) & (np.floor(array) == array)
        if not fits.all():
            place = tuple(np.argwhere(~fits)[0])
            raise TableError(f"{path}: column {name!r}, row {row_of(place[0]) + 1}: {array[place]} is not a "
                             f"whole number of type {dtype}")
    return array.astype(dtype, copy=False)


# ---------------------------------------------------------------- Parquet and ROOT

class _Column(NamedTuple):
    """One column of a chunk. For a list column values holds the elements of all rows in one array, lengths their number
    per row, and absent marks the rows without a list. null marks single values that are null (stored as 0 or "")."""
    values: Any
    null: Any
    lengths: Any = None
    absent: Any = None


@contextmanager
def _reading(path, package, what=""):
    """Errors of a reader package become TableError. The packages raise many types for a damaged file, so all are taken;
    only their calls belong inside."""
    try:
        yield
    except (TableError, MissingDependency, MemoryError):
        raise
    except ImportError as exc:  # a part of the package is not there, for example a decompressor
        raise MissingDependency(package) from exc
    except Exception as exc:
        raise TableError(f"cannot read {what}{path}: {type(exc).__name__}: {exc}") from exc


def _with_nulls(np, valid, null):
    """valid: the values of the rows that are not null. All rows, with 0 or "" at the nulls."""
    values = np.zeros(len(null), dtype=valid.dtype)
    values[~null] = valid
    return values


def _refuse_type(path, name, kind):
    raise TableError(f"{path}: column {name!r} has the type {kind}; need numbers, flags, text, or lists of these")


def _arrow_column(np, path, name, array, inner=False) -> _Column:
    import pyarrow as pa
    import pyarrow.compute as pc
    if isinstance(array, pa.ChunkedArray):
        array = array.combine_chunks()
        if isinstance(array, pa.ChunkedArray):  # one array cannot hold it (offsets of 32 bits)
            array = pa.concat_arrays([c.cast(pa.large_string()) for c in array.chunks])
    if pa.types.is_dictionary(array.type):
        array = array.dictionary_decode()
    kind, types = array.type, pa.types
    null = np.asarray(array.is_null().to_numpy(zero_copy_only=False), dtype=bool)
    if types.is_list(kind) or types.is_large_list(kind) or types.is_fixed_size_list(kind):
        if inner:
            _refuse_type(path, name, f"{kind} inside a list")
        lengths = pc.fill_null(pc.list_value_length(array), 0).to_numpy(zero_copy_only=False).astype(np.int64)
        return _arrow_column(np, path, name, array.flatten(), inner=True)._replace(lengths=lengths, absent=null)
    if types.is_null(kind):
        return _Column(np.zeros(len(array)), null)
    valid = array.drop_null()
    if types.is_binary(kind) or types.is_large_binary(kind):  # text of writers that do not mark it as such
        valid = valid.cast(pa.large_string())
        kind = valid.type
    if types.is_string(kind) or types.is_large_string(kind) or types.is_string_view(kind):
        return _Column(_with_nulls(np, _text_array(np, path, name, valid.to_pylist()), null), null)
    if not (types.is_integer(kind) or types.is_floating(kind) or types.is_boolean(kind)):
        _refuse_type(path, name, kind)
    return _Column(_with_nulls(np, valid.to_numpy(zero_copy_only=False), null), null)


def _parquet_file(path):
    try:
        import pyarrow.parquet as parquet
    except ImportError as exc:
        raise MissingDependency("pyarrow") from exc
    with _reading(path, "pyarrow"):
        return parquet.ParquetFile(path, page_checksum_verification=True)


def _parquet_folder(path):
    """The parts of a folder, or one file, as pyarrow.parquet.read_table takes them."""
    try:
        import pyarrow.parquet as parquet
    except ImportError as exc:
        raise MissingDependency("pyarrow") from exc
    for folder, inside, files in os.walk(path, followlinks=True):  # pyarrow leaves out a link to a missing file without a message
        inside[:] = [name for name in inside if not name.startswith(("_", "."))]
        for name in files:
            if not name.startswith(("_", ".")) and not os.path.exists(os.path.join(folder, name)):
                raise TableError(f"{os.path.join(folder, name)} is a link to a file that does not exist; its rows would be missing")
    with _reading(path, "pyarrow"):
        return parquet.ParquetDataset(path, page_checksum_verification=True)


def parquet_schema(path):
    """The Arrow schema of a file or a folder; the one of a folder has its hive partitions."""
    if Path(path).is_dir():
        return _parquet_folder(path).schema
    with _parquet_file(path) as source:
        return source.schema_arrow


def parquet_files(path) -> list[str]:
    """The files of a folder that make up the table, also those behind links."""
    return list(_parquet_folder(path).files)


def _keeps_values(stored, common) -> bool:
    """Whether a cast between two Arrow types gives the same values or an error."""
    import pyarrow as pa
    kinds = pa.types
    stored, common = (t.value_type if kinds.is_dictionary(t) else t for t in (stored, common))
    if stored == common or kinds.is_null(stored):
        return True
    lists = [kinds.is_list(t) or kinds.is_large_list(t) or kinds.is_fixed_size_list(t) for t in (stored, common)]
    if any(lists):
        return all(lists) and _keeps_values(stored.value_type, common.value_type)
    text = [kinds.is_string(t) or kinds.is_large_string(t) or kinds.is_string_view(t) or kinds.is_binary(t) or kinds.is_large_binary(t) for t in (stored, common)]
    if any(text):
        return all(text)
    if kinds.is_floating(stored) and kinds.is_floating(common):
        return stored.bit_width <= common.bit_width
    if kinds.is_boolean(common):
        return False
    if kinds.is_float16(common) and kinds.is_integer(stored):  # pyarrow rounds above 2048 without an error
        return stored.bit_width == 8
    numbers = [kinds.is_integer(t) or kinds.is_floating(t) or kinds.is_boolean(t) for t in (stored, common)]
    return all(numbers) or stored.id == common.id


def parquet_batches(path, names, rows):
    """(all column names, iterator of record batches of at most rows rows with the columns of names that the table has); at least one batch.

    pyarrow fills a column that a part of a folder lacks with nulls; when the parts are samples, these tell a model the class. So such a
    part is refused; and so is one whose type would be cast to that of the first part with other values, such as the text 04 to 4 or double
    to single precision. A cast that keeps every value, or that pyarrow refuses when it does not, stays."""
    table = _parquet_folder(path)
    header = table.schema.names
    wanted = [name for name in dict.fromkeys(names) if name in header]

    def batches():
        from pyarrow.dataset import get_partition_keys
        found = False
        with _reading(path, "pyarrow"):
            for fragment in table.fragments:
                own = {*fragment.physical_schema.names, *get_partition_keys(fragment.partition_expression)}
                if (absent := [name for name in wanted if name not in own]) and fragment.count_rows():
                    raise TableError(f"the part {fragment.path} has no column(s) {absent}, which other parts of the folder have")
                for name in own.intersection(wanted, fragment.physical_schema.names):
                    stored, common = fragment.physical_schema.field(name).type, table.schema.field(name).type
                    if not _keeps_values(stored, common) and fragment.count_rows():
                        raise TableError(f"the part {fragment.path} stores column {name!r} as {stored}, the first part as {common}: the conversion can "
                                         "change values. Write all parts with one type")
            for fragment in table.fragments:
                for batch in fragment.to_batches(schema=table.schema, columns=wanted, batch_size=rows):
                    if len(batch):
                        found = True
                        yield batch
            if not found:
                yield table.schema.empty_table().select(wanted)
    return header, batches()


def _folder_chunks(np, path, columns, chunk_rows):
    header = parquet_schema(path).names
    _check_names(path, header)
    wanted, first = _select(path, header, columns), 0
    _, parts = parquet_batches(path, wanted, chunk_rows or 100_000)
    if chunk_rows is None:
        import pyarrow as pa
        found = list(parts)
        with _reading(path, "pyarrow"):
            parts = [found[0] if len(found) == 1 else pa.Table.from_batches(found)]
    for part in parts:
        with _reading(path, "pyarrow"):
            chunk = {name: _arrow_column(np, path, name, part.column(name)) for name in wanted}
        yield first, chunk
        first += len(part)


def _parquet_chunks(np, path, columns, chunk_rows):
    if Path(path).is_dir():
        yield from _folder_chunks(np, path, columns, chunk_rows)
        return
    with _parquet_file(path) as source:
        header = source.schema_arrow.names
        _check_names(path, header)
        wanted, first = _select(path, header, columns), 0
        with _reading(path, "pyarrow"):
            parts = (iter([source.read(columns=wanted)]) if chunk_rows is None or not wanted else
                     source.iter_batches(batch_size=chunk_rows, columns=wanted))
        while True:
            with _reading(path, "pyarrow"):
                part = next(parts, None)
                if part is None and first == 0:
                    part = source.schema_arrow.empty_table()
                if part is None:
                    return
                if len(part) == 0 and first:
                    continue
                chunk = {name: _arrow_column(np, path, name, part.column(name)) for name in wanted}
            yield first, chunk
            if not len(part) or not wanted:
                return
            first += len(part)


def _awkward_column(np, path, name, array, inner=False) -> _Column:
    import awkward as ak
    null = np.asarray(ak.to_numpy(ak.is_none(array)), dtype=bool)
    layout = array[~null].layout
    while layout.is_option or layout.is_indexed:
        layout = layout.project()
    if layout.is_numpy and layout.purelist_depth > 1:
        layout = layout.to_RegularArray()
    if layout.parameter("__array__") in ("string", "bytestring"):
        text = [t.decode("utf-8") if isinstance(t, bytes) else t for t in ak.to_list(layout)]
        return _Column(_with_nulls(np, _text_array(np, path, name, text), null), null)
    if layout.is_unknown:  # an empty list column has no element type
        return _Column(np.zeros(len(null)), null)
    if layout.is_list and not inner:
        lengths = np.zeros(len(null), dtype=np.int64)
        lengths[~null] = ak.to_numpy(ak.num(layout, axis=1))
        return _awkward_column(np, path, name, ak.flatten(ak.Array(layout), axis=1), inner=True)._replace(
            lengths=lengths, absent=null)
    if not layout.is_numpy or layout.dtype.kind not in "iufb":
        _refuse_type(path, name, ak.type(array))
    return _Column(_with_nulls(np, np.asarray(layout.data), null), null)


@contextmanager
def _root_tree(path, tree):
    """(the tree, its column names). Without a name the file must hold exactly one tree."""
    try:
        import awkward  # noqa: F401
        import uproot
    except ImportError as exc:
        raise MissingDependency("uproot") from exc
    if not Path(path).is_file():
        raise TableError(f"cannot read {path}: no such file")
    with _reading(path, "uproot"):
        source = uproot.open({str(Path(path).absolute()): None})  # a mapping: a colon in the path is no separator
    with source:
        with _reading(path, "uproot"):
            trees = [k for k, kind in source.classnames(cycle=False).items() if kind in _TREES]
            if tree is None and len(trees) != 1:
                raise TableError(f"{path}: {'name one of the trees ' + str(trees) if trees else 'no tree in this file'}")
            tree = trees[0] if tree is None else tree
            if tree.partition(";")[0].strip("/") not in trees:
                raise TableError(f"{path}: no tree {tree!r} (the file has {trees})")
            found = source[tree]
            if found.classname != "ROOT::RNTuple":
                names = [k for k, b in found.iteritems(recursive=True, full_paths=True) if not b.branches]
            else:
                names = list(found.keys(recursive=False))
        _check_names(path, names)
        yield found, names


def _basket_ends(found, names) -> list[int]:
    """The rows at which the clusters end, or the baskets of the branch that has the largest ones."""
    if found.classname == "ROOT::RNTuple":
        return [int(c.num_first_entry + c.num_entries) for c in found.cluster_summaries]
    ends = [[int(e) for e in found[name].entry_offsets[1:]] for name in names]
    return min(ends, key=len, default=[])


def branch_array(found, name, library, start, stop):
    """The rows from start to stop of a branch, or of a field whose name may hold a dot: found[name] would take that for a field inside a field."""
    place = {"library": library, "entry_start": start, "entry_stop": stop}
    if found.classname == "ROOT::RNTuple" and set(name) & set("./\\"):
        return found.arrays(filter_name=lambda field: field == name, **place)[name]
    return found[name].array(**place)


def late_fields(path, tree, names) -> list[str]:
    """The fields of an RNTuple whose values begin after row 0; the format gives 0 or an empty text for the rows before. Of a TTree none."""
    with _root_tree(path, tree) as (source, _):
        if source.classname != "ROOT::RNTuple":
            return []
        fields, late = source.field_records, set()
        for column in source.column_records:
            number = column.field_id
            while fields[number].parent_field_id != number:
                number = fields[number].parent_field_id
            if column.first_element_index:
                late.add(fields[number].field_name)
    return [name for name in names if name in late]


def _root_chunks(np, path, columns, chunk_rows, tree):
    """A basket is unpacked as a whole. So a chunk far smaller than the baskets is cut from a block that is read up to the
    end of the basket and kept; a chunk also ends where such a block ends."""
    with _root_tree(path, tree) as (found, names):
        leaves = leaf_names(path, names, names if columns is None else [columns] if isinstance(columns, str) else columns)
        wanted, rows = _select(path, [*names, *leaves], names if columns is None else columns), int(found.num_entries)
        step = chunk_rows or max(rows, 1)
        with _reading(path, "uproot"):
            ends = _basket_ends(found, [leaves[name] for name in wanted]) if step < rows else []
        first = start = stop = 0  # the block holds the rows from start to stop
        while True:
            if first >= stop:
                start = first
                stop = min(first + step, rows)
                end = next((e for e in ends if e >= stop), stop)
                stop = min(end, rows) if end - stop >= step else stop
                block = {}
                for name in wanted:
                    with _reading(path, "uproot", f"column {name!r} of "):
                        block[name] = branch_array(found, leaves[name], "ak", start, stop)
            last, chunk = min(first + step, stop), {}
            for name in wanted:
                with _reading(path, "uproot", f"column {name!r} of "):
                    chunk[name] = _awkward_column(np, path, name, block[name][first - start:last - start])
            counts = {name: len(c.null if c.lengths is None else c.lengths) for name, c in chunk.items()}
            if short := {name: count for name, count in counts.items() if count != last - first}:
                raise TableError(f"{path}: the columns differ in their number of rows, {short} instead of {last - first} after row {first}: a branch "
                                 "made after the first events holds its values from row 1 on, beside the wrong events")
            yield first, chunk
            first = last
            if first >= rows:
                return


def _column_chunks(np, kind, path, columns, chunk_rows, tree):
    if kind == ".parquet":
        return _parquet_chunks(np, path, columns, chunk_rows)
    return _root_chunks(np, path, columns, chunk_rows, tree)


def _column_cells(np, column: _Column) -> list:
    cells = column.values.tolist()
    for i in np.flatnonzero(column.null):
        cells[i] = None
    if column.lengths is None:
        return cells
    ends = np.cumsum(column.lengths).tolist()
    return [None if absent else cells[end - length:end]
            for absent, length, end in zip(column.absent.tolist(), column.lengths.tolist(), ends)]


def _with_empty_cells(np, path, name, column: _Column):
    """A stored column in which a null is an empty cell: NaN in a float type, otherwise "" among the values as text."""
    values = _stored_array(path, name, column.values)
    if values.dtype.kind == "f":
        values = values.copy()
        values[column.null] = np.nan
        return values
    texts = values.astype(np.str_)
    texts[column.null] = ""
    return texts


def _column_array(np, path, name, column: _Column, first, stored, dtype, nulls_allowed=False):
    """The array of the interface; first: the table row of the first row of the chunk."""
    if nulls_allowed and stored and column.lengths is None and column.null.any() and column.values.dtype.kind != "b":
        return _with_empty_cells(np, path, name, column)
    ends = None if column.lengths is None else np.cumsum(column.lengths)

    def row_of(i):
        return first + int(i if ends is None else np.searchsorted(ends, i, side="right"))
    if ends is not None and column.absent.any():
        raise TableError(f"{path}: column {name!r}, row {first + int(np.argmax(column.absent)) + 1}: null instead of a list")
    if column.null.any() and (stored or dtype.kind in "iu"):
        where = f"{path}: column {name!r}, row {row_of(np.argmax(column.null)) + 1}"
        raise TableError(f"{where}: null in a column that is read {'as stored' if stored else f'as {dtype}'}")
    if stored:
        values = _stored_array(path, name, column.values)
    else:
        values = _numeric_array(np, path, name, column.values, dtype, row_of)
        if column.null.any():
            values = values.copy()
            values[column.null] = np.nan
    if ends is None:
        return values
    out = np.empty(len(ends), dtype=object)
    for i, (length, end) in enumerate(zip(column.lengths.tolist(), ends.tolist())):
        out[i] = values[end - length:end]
    return out


def _float_or_integer_type(np, dtype):
    try:
        dtype = np.dtype(dtype)
    except TypeError as exc:
        raise TableError(f"unknown dtype {dtype!r}: {exc}") from None
    if dtype.kind not in "iuf":
        raise TableError(f"dtype {dtype} is no float or integer type; name text and flags in as_stored")
    return dtype


# ---------------------------------------------------------------- interface

def table_columns(path, *, tree: str | None = None) -> list[str]:
    """The column names in file order, without reading the rows."""
    kind = _table_format(path, tree)
    if kind == ".csv":
        chunks = _csv_chunks(path, None, 1)
        try:
            return list(next(chunks)[1])
        finally:
            chunks.close()
    np = _numpy()
    if kind == ".parquet":
        names = parquet_schema(path).names
        _check_names(path, names)
        return names
    if kind == ".root":
        with _root_tree(path, tree) as (_, names):
            return names
    with _open_npz(np, path) as archive:
        return list(archive.files)


def read_cells(path, columns=None, *, tree: str | None = None) -> dict[str, list]:
    """Every wanted column as a list of its values as stored: text for CSV; text, int, float or bool otherwise, None
    for a null, and a list for a row of a list column."""
    kind = _table_format(path, tree)
    if kind == ".csv":
        return next(_csv_chunks(path, columns, None))[1]
    if kind in _COLUMNAR:
        np = _numpy()
        return {name: _column_cells(np, c) for name, c in next(_column_chunks(np, kind, path, columns, None, tree))[1].items()}
    return {name: _stored_array(path, name, a).tolist() for name, a in _npz_arrays(_numpy(), path, columns).items()}


def iter_table(path, columns=None, *, as_stored=(), dtype="float64", chunk_rows: int | None = 100_000,
               tree: str | None = None, nulls_allowed=(), types: dict | None = None):
    """Yield {column: array} for consecutive chunks of at most chunk_rows rows (None: one chunk). A chunk can be shorter,
    for example at the end of a basket. The first chunk comes also for a table without rows, so that its columns are known.

    nulls_allowed: columns of as_stored in which a null (Parquet, RNTuple) is an empty cell instead of an error: NaN in a float type,
    otherwise "" and the other values of this chunk as text.
    types: a dictionary that gets, before each chunk, the NumPy type in which the file holds each column (of the elements of a list
    column), None for a column of a CSV file."""
    if chunk_rows is not None and (isinstance(chunk_rows, bool) or not isinstance(chunk_rows, int) or chunk_rows < 1):
        raise TableError("chunk_rows must be a positive integer or None")
    kind, np = _table_format(path, tree), _numpy()
    dtype = _float_or_integer_type(np, dtype)
    stored, nulls_allowed = ({names} if isinstance(names, str) else set(names) for names in (as_stored, nulls_allowed))
    header = table_columns(path, tree=tree)
    absent = sorted(stored - {*header, *(leaf_names(path, header, stored) if kind == ".root" else ())})
    if absent:
        raise TableError(f"{path}: column(s) {absent} not found")
    if kind == ".csv":
        for first, cells in _csv_chunks(path, columns, chunk_rows):
            if types is not None:
                types.update(dict.fromkeys(cells))
            yield {name: _text_array(np, path, name, c) if name in stored else _numbers(np, path, name, c, first, dtype)
                   for name, c in cells.items()}
        return
    if kind in _COLUMNAR:
        for first, chunk in _column_chunks(np, kind, path, columns, chunk_rows, tree):
            if types is not None:
                types.update({name: c.values.dtype for name, c in chunk.items()})
            yield {name: _column_array(np, path, name, c, first, name in stored, dtype, name in nulls_allowed) for name, c in chunk.items()}
        return
    arrays = _npz_arrays(np, path, columns)
    if types is not None:
        types.update({name: a.dtype for name, a in arrays.items()})
    arrays = {name: _stored_array(path, name, a) if name in stored else _numeric_array(np, path, name, a, dtype) for name, a in arrays.items()}
    rows = len(next(iter(arrays.values()))) if arrays else 0
    step = chunk_rows or max(rows, 1)
    for start in range(0, max(rows, 1), step):
        yield {name: a[start:start + step] for name, a in arrays.items()}


def read_table(path, columns=None, *, as_stored=(), dtype="float64", tree: str | None = None) -> dict:
    """The whole table: {column: array}. columns: the wanted ones (default all), in the order of the result."""
    return next(iter_table(path, columns, as_stored=as_stored, dtype=dtype, chunk_rows=None, tree=tree))

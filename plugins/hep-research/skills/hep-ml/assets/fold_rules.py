"""Fold rules of hep-ml: the form of a key column, the fold of an event and the fold of a group (standard library).

One module holds the exact strings that are hashed, so that training, application to new samples and split building give
one event the same fold.

  key_form(values)              form of one key column, "integer" or "text", and its keys as text
  keys_in_form(values, form)    the keys of another sample in a recorded form; a value that does not fit is refused
  event_key(parts)              one event's key: the key itself, or a JSON list of the keys of several columns
  event_fold(key, folds)        int key: key mod folds; str key: sha256(key) mod folds
  assign_event_folds(...)       the three steps for whole columns, with a recorded form and method if there are any
  is_validation(key, fraction)  whether an event of the training folds belongs to the validation part
  group_hash, group_fold, group_fraction   the salted hash of a group, its fold, and a number in [0, 1)

Key form. A column is "integer" when every value is an integer, a whole-number float below 2^53, or text that is a plain
decimal integer without leading zeros or a plus sign ("12", "-3", and "12.0", whose zero fraction is removed first).
Negative zero (-0.0, "-0", "-0.0") is the integer "0".
Otherwise it is "text": every value is written as canonical_key(value, case_sensitive=True) of check_split_integrity.py
writes it ("007.0" is "007"). Case is kept. An integer never passes through float.

Method. One key column whose keys are all whole numbers: "event number mod K", also for text such as "007", which is
number 7. Otherwise "sha256(event key) mod K".

Strings that are hashed (UTF-8; H = the first 16 hexadecimal digits of the SHA-256 as an integer):
  event fold       the event key, for example  12  or  ["1", "12"]     fold = H mod K
  validation part  validation:<event key>                              in the part when H / 2^64 < fraction
  group            ["group", "<salt>", "<group>"]  as JSON (ASCII)     fold = H mod K; fraction = (H >> 11) / 2^53
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import sys
from pathlib import Path

_SCRIPTS = str(Path(__file__).resolve().parents[1] / "scripts")
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)
from check_split_integrity import canonical_key  # noqa: E402  (one normalization for all split tools)

KEY_FORMS = ("integer", "text")
MAX_WHOLE_FLOAT = 2 ** 53  # from here on a float no longer names one integer
_PLAIN_INTEGER = re.compile(r"-?(?:0|[1-9][0-9]*)")


def _stored(values) -> list:
    """Python objects of a column: a NumPy array gives its own scalars, never a common type of mixed values."""
    return values.tolist() if hasattr(values, "tolist") else list(values)


def _text_and_integer(value) -> tuple[str, bool]:
    text = canonical_key(value, case_sensitive=True)
    if isinstance(value, float):
        return text, value.is_integer() and abs(value) < MAX_WHOLE_FLOAT
    return text, _PLAIN_INTEGER.fullmatch(text) is not None


def _integer_key(text: str) -> str:
    return "0" if text == "-0" else text


def key_form(values) -> tuple[str, list[str]]:
    """(form, keys as text) of one key column. Booleans, lists and objects raise ValueError."""
    parts = [_text_and_integer(v) for v in _stored(values)]
    if all(whole for _, whole in parts):
        return "integer", [_integer_key(text) for text, _ in parts]
    return "text", [text for text, _ in parts]


def keys_in_form(values, form: str) -> list[str]:
    """The keys of a new sample in a recorded form; ValueError when a value does not fit an integer column."""
    if form not in KEY_FORMS:
        raise ValueError(f"unknown key form {form!r} (one of {KEY_FORMS})")
    keys = []
    for row, value in enumerate(_stored(values)):
        text, whole = _text_and_integer(value)
        if form == "integer" and not whole:
            raise ValueError(f"row {row}: {value!r} does not fit an integer key column")
        keys.append(_integer_key(text) if form == "integer" else text)
    return keys


def event_key(parts) -> str:
    """The key of one event from the keys of its columns: the key itself, or a JSON list for several columns."""
    parts = list(parts)
    return parts[0] if len(parts) == 1 else json.dumps(parts)


def _hash(text: str) -> int:
    return int(hashlib.sha256(text.encode()).hexdigest()[:16], 16)


def _check_folds(folds) -> None:
    if isinstance(folds, bool) or not isinstance(folds, int) or folds < 2:
        raise ValueError("the number of folds must be an integer >= 2")


def event_fold(key, folds: int) -> int:
    """Fold of one event: an int key is an event number (key mod folds), a str key is hashed."""
    _check_folds(folds)
    if isinstance(key, bool) or not isinstance(key, (int, str)):
        raise ValueError(f"an event key is an int (event number) or a str (hashed), not {key!r}")
    return key % folds if isinstance(key, int) else _hash(key) % folds


def event_number(key: str) -> int | None:
    """The whole number a key names ("12", "007", "1e3"), or None."""
    try:
        return int(key)
    except ValueError:
        pass
    try:
        number = float(key)
    except ValueError:
        return None
    return int(number) if math.isfinite(number) and number.is_integer() else None


def number_method(folds: int) -> str:
    return f"event number mod {folds}"


def hash_method(folds: int) -> str:
    return f"sha256(event key) mod {folds}"


def assign_event_folds(columns, folds: int, forms=None, method: str | None = None) -> dict:
    """Keys and folds of all events: {"keys", "forms" (one per column), "method", "folds"}.

    columns: one sequence of values per key column, in the order in which they are hashed. forms and method: those a
    training run recorded; they are then applied, never derived again from the new sample (ValueError when they do not
    fit it).
    """
    _check_folds(folds)
    columns = [_stored(c) for c in columns]
    if not columns or len({len(c) for c in columns}) != 1:
        raise ValueError("need at least one key column, and columns of one length")
    if forms is None:
        found = [key_form(c) for c in columns]
        forms, texts = [f for f, _ in found], [t for _, t in found]
    else:
        forms = list(forms)
        if len(forms) != len(columns):
            raise ValueError(f"{len(forms)} recorded key forms for {len(columns)} key columns")
        texts = [keys_in_form(c, f) for c, f in zip(columns, forms)]
    keys = [event_key(parts) for parts in zip(*texts)]
    if method not in (None, number_method(folds), hash_method(folds)):
        raise ValueError(f"unknown fold method {method!r} for {folds} folds")
    numbers = [event_number(k) for k in keys] if len(columns) == 1 and method != hash_method(folds) else [None]
    if None not in numbers:
        return {"keys": keys, "forms": forms, "method": number_method(folds),
                "folds": [event_fold(n, folds) for n in numbers]}
    if method == number_method(folds):
        raise ValueError("the recorded method is the event number, but a key of this sample is no whole number")
    return {"keys": keys, "forms": forms, "method": hash_method(folds), "folds": [event_fold(k, folds) for k in keys]}


def is_validation(key: str, fraction: float) -> bool:
    """Whether an event of the training folds goes to the validation part; all rows of one key go together."""
    return _hash(f"validation:{key}") / 2.0 ** 64 < fraction


def group_hash(group: str, salt: str) -> int:
    """The salted 64-bit hash of a group. group: its normalized text, as the "groups" of a split manifest hold it."""
    if not isinstance(group, str) or not isinstance(salt, str):
        raise ValueError("group and salt must be text (write the group as the split manifest does)")
    return _hash(json.dumps(["group", salt, group]))


def group_fold(group: str, salt: str, folds: int) -> int:
    """Fold of a group. It depends on nothing but the group, the salt and the number of folds."""
    _check_folds(folds)
    return group_hash(group, salt) % folds


def group_fraction(group: str, salt: str) -> float:
    """A number in [0, 1), uniform over groups: the position of the group for splits by fractions."""
    return (group_hash(group, salt) >> 11) / 2.0 ** 53

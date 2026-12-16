#!/usr/bin/env python3
"""Statistical correlation of measurements that share events: the Poisson bootstrap with event-keyed weights
(hep-statistics UNC-2). The weight hash is standard library; correlate and covariance need NumPy.

Each replica r gives every event a weight w_er ~ Poisson(1). Each measurement is recomputed from the weighted events.
The spread of the replicas over r estimates the statistical covariance of the measurements, overlaps included. The
weight of event e in replica r depends only on the event's declared key, the namespace and r, never on the order of the
events or on which analysis computes it. Two analyses that declare the same weight scheme therefore give the same
weights to the same events, so their replicas can be paired. Bootstrap covariances are plug-in estimates conditional
on the observed sample.

Weight scheme (SCHEME, version 1; any language can reproduce it):
  1. Key: the event's declared key values, in the fixed role order sample, run, block, event, stream (only the declared
     roles; single-analysis scope: the role index), each an integer or a string, made canonical first so that the JSON
     type an input format happens to use does not change the weights (one analysis may read event numbers from ROOT as
     integers, another from CSV as text): a string of decimal digits in canonical form ("0" or an optional "-" and no
     leading zero: "17", "-3") is the integer it spells; other strings that look like integers ("007", "+5", "-0",
     " 5", "5 ") are rejected as ambiguous; any other non-empty string stays a string and may hold no control
     character (U+0000-U+001F, U+007F). Exactly: a string matching the regular expression (?:0|-?[1-9][0-9]*) in
     full, with ASCII digits 0-9 only, is an integer (at most 4300 digits; longer keys are rejected); a string matching
     \\s*[-+]?[0-9]+\\s* in full (ASCII digits; \\s is Python's Unicode whitespace: str.isspace, which includes
     U+0009-U+000D, U+0020, U+0085, U+00A0, U+1680, U+2000-U+200A, U+2028, U+2029, U+202F, U+205F, U+3000 and
     U+001C-U+001F, but not U+FEFF) and not the first form is rejected; everything else stays a string as given, with
     no Unicode normalization (NFC "e-acute" and its NFD form are different keys), and digits of other scripts
     ("١٢") are ordinary text. Integer keys are limited to 4300 decimal digits as well. Within one input each role
     holds integers only or strings only (rejected otherwise). key_bytes and event_hash apply this canonical form
     themselves (integers pass unchanged), so a caller that hashes keys directly gets the same weights. Encoding: the UTF-8 bytes of the JSON array [namespace, scope, (seed, single-analysis), value_1, ...],
     written without spaces (separators "," and ":"); integers in decimal, strings in double quotes with only '"' and
     '\\' escaped (as '\\"' and '\\\\'), every other character, non-ASCII included, written as itself.
  2. h = the 8-byte BLAKE2b digest of those bytes (hashlib.blake2b(digest_size=8)), read as a little-endian unsigned
     64-bit integer.
  3. Replica r (r = 0, 1, ...): z = SplitMix64 output number r + 1 with seed h, that is s = (h + (r + 1) * G) mod 2^64,
     G = 0x9E3779B97F4A7C15; z = (s ^ (s >> 30)) * 0xBF58476D1CE4E5B9; z = (z ^ (z >> 27)) * 0x94D049BB133111EB;
     z = z ^ (z >> 31) (products mod 2^64).
  4. u = z >> 11 (53 bits); the weight is the number of thresholds T_k <= u, T_k = floor(2^53 P(X <= k)) for
     X ~ Poisson(1), k = 0 ... 16 (POISSON1_THRESHOLDS). Integer comparisons only: no floating point in the weights.
     The weights run from 0 to 17; the mass cut above 17 is below 1e-15.
Two different keys whose 64-bit hashes collide get identical weights (probability about n^2 / 2^65 for n events,
3e-4 at 1e8 events; the effect on a covariance is negligible); duplicate keys are detected on the key bytes, not on
the hash. The scheme digest (scheme_digest) is the SHA-256 of the normalized declaration (hash name, namespace, scope, kind,
roles, stream policy, seed). Field names are not part of it: one analysis may call the block field "lumi" and another
"lb" and still share weights.

Scopes:
  cross-analysis   weights shared between analyses. Needs unique event keys: data at least run and event number
                   (block, the luminosity or time block, when the experiment has one) and a stream policy
                   (physical-event: an event recorded in several streams has one key and one weight; per-stream: the
                   stream is part of the key); simulation at least the sample (dataset) identifier and the event number.
                   Without event keys the input is rejected.
  single-analysis  weights from a declared integer seed and the event index (role index, or the position in the event
                   list); only for measurements of one analysis: covariance refuses to pair them across analyses.

Subcommands:
  weights     the weights of each event for replicas [first, first + R) (standard library; at most 1e6 numbers).
  correlate   event-level input: every event's contribution to named channels (and per-event values); measurements
              are sums, weighted means or ratios of the channels. Every replica refills them from the weighted events,
              so an event that enters several channels or measurements is resampled once. Output: nominal values,
              bootstrap standard errors, covariance, correlation, the standard error of each correlation coefficient
              (1 - rho^2) / sqrt(R), the replicas needed for the declared tolerance, and for pairs of sums the exact
              bootstrap covariance sum_e a_e b_e (the R -> infinity limit). --emit-replicas adds the replica values in
              the form covariance reads.
  covariance  replica values computed elsewhere (each analysis reruns its full chain, fits and data-driven steps
              included, once per replica with these weights): pairs them by replica index and gives the same output.
              Every measurement carries the scheme it used; different schemes, replica ranges or a single-analysis
              scheme across analyses are rejected.

Input JSON:
  weights:    {"scheme": SCHEME_DECL, "events": [{"key": {field: value}}, ...]}
  correlate:  {"scheme": SCHEME_DECL, "events": [{"key": {...}, "channels": {name: contribution},
               "values": {name: number}}], "measurements": [{"name", "statistic": "sum", "channel"} |
               {"name", "statistic": "mean", "channel", "value"} | {"name", "statistic": "ratio", "numerator",
               "denominator"}]}
  covariance: {"measurements": [{"name", "analysis", "scheme": SCHEME_DECL, "first_replica", "replicas": [number or
               null (the measurement is undefined in that replica, for example a failed fit), ...],
               "nominal"?, "events"?: number of events, "effective_events"?}],
               "chain"?: "the data-dependent steps each replica reran (free text)"}
  SCHEME_DECL: {"scope": "cross-analysis" | "single-analysis", "namespace"?: text (default NAMESPACE),
                "kind": "data" | "simulation" (cross-analysis), "fields": {role: field name} (roles sample, run,
                block, event, stream; single-analysis: index, optional), "stream_policy": "physical-event" |
                "per-stream" (data), "seed": integer (single-analysis)}
A contribution is the event's weight in the channel (1 for a counted event; signed weights allowed); a channel an event
does not enter is left out. Duplicate event keys are rejected.

Applicability (contracts/tool_contracts/poisson_bootstrap.json, through core/stats/applicability_table.json;
--applicability FILE for overrides): event-keys-declared and event-keys-unique (reject), bootstrap-counts-sufficient
(warn: below 10 effective events a measurement's plug-in covariance is unreliable; use a model-based covariance),
replicas-defined (fail: a mean or ratio undefined in a replica), replicas-converged (calibrate: the largest standard
error of a correlation coefficient above the tolerance 0.03 means more replicas are needed; the run is incomplete and
reports replicas_needed), covariance-positive-definite (refuse: a correlation of +-1 or too few replicas; never
repaired), same-weight-scheme and scheme-scope (reject, covariance), weights-through-chain (declared; warn when the
replicas' data-dependent steps are not declared to have used the weights). Thresholds and the default of 2000
replicas are [Proposal] defaults.

Usage:
  python3 core/stats/poisson_bootstrap.py weights --input events.json --replicas 10
  python3 core/stats/poisson_bootstrap.py correlate --input events.json --replicas 2000 [--first-replica 0] \\
      [--emit-replicas]
  python3 core/stats/poisson_bootstrap.py covariance --input replicas.json
Importable (MOD-1, SEL-5, cutflow tools): normalize_scheme, scheme_digest, event_hash, poisson_weight (standard
library), event_weights (NumPy array, events x replicas), replica_statistics, replica_covariance,
correlation_standard_errors, replicas_needed.
Exit codes: 0 ok; 1 refused or failed (an applicability condition); 2 rejected input; 3 incomplete (replicas not
converged, NumPy missing, or a missing applicability declaration).
"""
from __future__ import annotations
if __name__ == "__main__":  # hep-research interpreter guard (tests/tools/test_python_compat.py)
    import sys as _sys
    from pathlib import Path as _Path
    _sys.dont_write_bytecode = True
    _root = str(_Path(__file__).resolve().parents[2])
    if _root not in _sys.path:
        _sys.path.insert(0, _root)
    try:
        from core.interpreter_guard import guard as _guard
    except ImportError:  # copied outside the plugin
        pass
    else:
        _guard()

import sys as _sys
from pathlib import Path as _Path

if __package__ in (None, ""):  # run as a script: put the plugin root on sys.path
    _sys.path.insert(0, str(_Path(__file__).resolve().parents[2]))

import argparse
import hashlib
import json
import math
import re
import sys
from typing import Any, cast

from core import trace
from core.stats import _linalg, applicability

LABEL = "[General method]"
ENTRY = "core/stats/poisson_bootstrap.py"  # the key of this module's declarations in the applicability table
SCHEME = "blake2b64-splitmix64-poisson1/1"
NAMESPACE = "hep-research-poisson-bootstrap"
SCOPES = ("cross-analysis", "single-analysis")
KINDS = ("data", "simulation")
STREAM_POLICIES = ("physical-event", "per-stream")
ROLE_ORDER = ("sample", "run", "block", "event", "stream")
REQUIRED_ROLES = {"data": ("run", "event"), "simulation": ("sample", "event")}
STATISTICS = ("sum", "mean", "ratio")
MASK64 = (1 << 64) - 1
GOLDEN = 0x9E3779B97F4A7C15
MIX1, MIX2 = 0xBF58476D1CE4E5B9, 0x94D049BB133111EB
# floor(2^53 P(X <= k)), X ~ Poisson(1), k = 0 ... 16 (80-digit decimal arithmetic; tests recompute them)
POISSON1_THRESHOLDS = (
    3313563428353947, 6627126856707895, 8283908570884869, 8836169142277194, 8974234285125275,
    9001847313694891, 9006449485123161, 9007106938184342, 9007189119816990, 9007198251109506,
    9007199164238758, 9007199247250508, 9007199254168154, 9007199254700280, 9007199254738289,
    9007199254740823, 9007199254740982,
)
MIN_REPLICAS, MAX_REPLICAS = 2, 100_000     # replica ranges beyond MAX_REPLICAS are partitioned (--first-replica)
MAX_FIRST_REPLICA = 2 ** 40
MAX_PRINTED_WEIGHTS = 1_000_000             # weights: events x replicas printed
MAX_WEIGHT_DRAWS = 2_000_000_000            # correlate: events x replicas per run (run time; partition the replicas)
DEFAULT_REPLICAS = 2000
EVENT_BLOCK, REPLICA_BLOCK = 32768, 256     # NumPy working-set blocks (about 64 MB of weights)


class BootstrapError(ValueError):
    """Unusable input (rejected, exit 2)."""


class MissingDependency(RuntimeError):
    """NumPy is needed (missing-dependency, exit 3)."""


def _numpy():
    try:
        import numpy as np
    except ImportError:
        raise MissingDependency("NumPy is required for this subcommand: pip install numpy") from None
    return np


# ----------------------------------------------------------------------------- weight scheme
def _text(x, what: str) -> str:
    if not isinstance(x, str) or not x:
        raise BootstrapError(f"{what} must be a non-empty string")
    return x


def normalize_scheme(decl) -> dict:
    """The validated declaration: {hash, namespace, scope, kind, fields {role: field}, roles, stream_policy, seed}.
    Raises BootstrapError for a malformed declaration (the event-key condition itself is checked per event)."""
    if not isinstance(decl, dict):
        raise BootstrapError("scheme must be an object: {scope, namespace?, kind, fields, stream_policy?, seed?}")
    extra = set(decl) - {"scope", "namespace", "kind", "fields", "stream_policy", "seed", "hash"}
    if extra:
        raise BootstrapError(f"unknown scheme fields: {', '.join(sorted(extra))}")
    if decl.get("hash", SCHEME) != SCHEME:
        raise BootstrapError(f"scheme hash {decl.get('hash')!r} is not {SCHEME} (the only weight scheme implemented)")
    scope = decl.get("scope")
    if scope not in SCOPES:
        raise BootstrapError(f"scheme scope must be one of {', '.join(SCOPES)} (no default)")
    namespace = _text(decl.get("namespace", NAMESPACE), "scheme namespace")
    if canonical_key_value(namespace) != namespace:
        raise BootstrapError("scheme namespace must be a non-numeric string without control characters")
    fields = decl.get("fields", {})
    if not isinstance(fields, dict) or not all(isinstance(k, str) for k in fields):
        raise BootstrapError("scheme fields must be an object {role: field name}")
    for role, name in fields.items():
        _text(name, f"scheme field of role {role!r}")
    out = {"hash": SCHEME, "namespace": namespace, "scope": scope, "kind": None, "fields": dict(fields), "roles": [],
           "stream_policy": None, "seed": None}
    if scope == "single-analysis":
        if set(fields) - {"index"}:
            raise BootstrapError("a single-analysis scheme takes only the role index (or none: the list position)")
        seed = decl.get("seed")
        if isinstance(seed, bool) or not isinstance(seed, int):
            raise BootstrapError("a single-analysis scheme needs an integer seed (recorded)")
        for k in ("kind", "stream_policy"):
            if k in decl:
                raise BootstrapError(f"scheme {k} applies to the cross-analysis scope only")
        out.update(seed=seed, roles=["index"])
        return out
    if "seed" in decl:
        raise BootstrapError("a cross-analysis scheme takes no seed: the weights follow from the event keys")
    kind = decl.get("kind")
    if kind not in KINDS:
        raise BootstrapError(f"a cross-analysis scheme needs kind {' or '.join(KINDS)}")
    unknown = set(fields) - set(ROLE_ORDER)
    if unknown:
        raise BootstrapError(f"unknown key roles {sorted(unknown)}; roles are {', '.join(ROLE_ORDER)}")
    policy = decl.get("stream_policy")
    if kind == "data":
        if policy not in STREAM_POLICIES:
            raise BootstrapError(f"data needs a stream_policy: {' or '.join(STREAM_POLICIES)}")
        if (policy == "per-stream") != ("stream" in fields):
            raise BootstrapError("stream_policy per-stream needs the role stream, and only it")
    elif policy is not None:
        raise BootstrapError("stream_policy applies to data only")
    out.update(kind=kind, stream_policy=policy, roles=[r for r in ROLE_ORDER if r in fields])
    return out


def scheme_declaration(scheme: dict) -> dict:
    """The declaration (input form) of a normalized scheme: what each replica set carries for covariance."""
    out = {"scope": scheme["scope"], "namespace": scheme["namespace"], "fields": dict(scheme["fields"])}
    out.update({k: scheme[k] for k in ("kind", "stream_policy", "seed") if scheme[k] is not None})
    return out


def scheme_digest(scheme: dict) -> str:
    """SHA-256 of the normalized declaration without the field names (they do not enter the weights)."""
    core = {k: scheme[k] for k in ("hash", "namespace", "scope", "kind", "roles", "stream_policy", "seed")}
    return hashlib.sha256(json.dumps(core, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def keys_missing_roles(scheme: dict) -> list[str]:
    """The roles a cross-analysis scheme must declare and does not (empty for single-analysis)."""
    if scheme["scope"] != "cross-analysis":
        return []
    return [r for r in REQUIRED_ROLES[scheme["kind"]] if r not in scheme["fields"]]


_CANONICAL_INT = re.compile(r"(?:0|-?[1-9][0-9]*)\Z")
_INT_LIKE = re.compile(r"\s*[-+]?[0-9]+\s*\Z")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


MAX_KEY_DIGITS = 4300  # Python's default int-to-text limit: a longer integer key has no portable text form
MAX_KEY_INT_BITS = 14000  # below 10^4214: certainly within MAX_KEY_DIGITS


def _decimal_digits_ok(v: int) -> bool:
    try:
        return len(str(abs(v))) <= MAX_KEY_DIGITS
    except ValueError:  # beyond the interpreter's int-to-text limit
        return False


def canonical_key_value(v):
    """The canonical form of one key value (scheme step 1), or None when it is not acceptable: an integer stays; a
    canonical decimal string ("17", "-3") becomes that integer; another integer-like string ("007", "+5", "-0", " 5")
    is ambiguous; any other non-empty string without control characters stays a string. Booleans and floats are
    refused (no unambiguous text form)."""
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v if v.bit_length() <= MAX_KEY_INT_BITS or _decimal_digits_ok(v) else None
    if not isinstance(v, str) or not v or _CONTROL.search(v):
        return None
    try:
        v.encode("utf-8")
    except UnicodeEncodeError:  # a lone surrogate has no UTF-8 form
        return None
    if _CANONICAL_INT.match(v):
        if len(v.lstrip("-")) > MAX_KEY_DIGITS:
            return None
        return int(v)
    if _INT_LIKE.match(v):
        return None
    return v


def key_values(scheme: dict, event: dict, position: int) -> list | None:
    """The canonical key values of one event in role order, or None when a declared key field is missing or its value
    is not acceptable (canonical_key_value)."""
    if scheme["scope"] == "single-analysis":
        if "index" not in scheme["fields"]:
            return [position]
        raw = event.get("key")
        v = raw.get(scheme["fields"]["index"]) if isinstance(raw, dict) else None
        return [v] if isinstance(v, int) and not isinstance(v, bool) else None
    raw = event.get("key")
    if not isinstance(raw, dict):
        return None
    vals = []
    for role in scheme["roles"]:
        v = canonical_key_value(raw.get(scheme["fields"][role]))
        if v is None:
            return None
        vals.append(v)
    return vals


def mixed_type_roles(scheme: dict, values: list) -> list[str]:
    """The roles that hold integers for some events and strings for others (after canonicalization)."""
    if scheme["scope"] != "cross-analysis":
        return []
    rows = [v for v in values if v is not None]
    return [role for i, role in enumerate(scheme["roles"])
            if len({isinstance(v[i], int) for v in rows}) > 1]


def key_bytes(scheme: dict, values: list) -> bytes:
    """The key bytes of scheme step 1. Each value is made canonical first (canonical_key_value: integers pass
    unchanged, "42" becomes 42); a value without a canonical form raises BootstrapError."""
    canon = [canonical_key_value(v) for v in values]
    if any(c is None for c in canon):
        bad = next(v for v, c in zip(values, canon) if c is None)
        raise BootstrapError(f"key value {bad!r:.60} has no canonical form (an integer, a canonical decimal string, or "
                             "a non-numeric string without control characters)")
    head = [scheme["namespace"], scheme["scope"]] + ([scheme["seed"]] if scheme["scope"] == "single-analysis" else [])
    return json.dumps(head + canon, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def event_hash(scheme: dict, values: list) -> int:
    """h: the 8-byte BLAKE2b digest of the key bytes (values made canonical) as a little-endian unsigned integer."""
    return int.from_bytes(hashlib.blake2b(key_bytes(scheme, values), digest_size=8).digest(), "little")


def _splitmix(h: int, r: int) -> int:
    s = (h + (r + 1) * GOLDEN) & MASK64
    z = ((s ^ (s >> 30)) * MIX1) & MASK64
    z = ((z ^ (z >> 27)) * MIX2) & MASK64
    return z ^ (z >> 31)


def poisson_weight(h: int, r: int) -> int:
    """The Poisson(1) weight of the event with hash h in replica r (standard library reference implementation)."""
    u = _splitmix(h, r) >> 11
    k = 0
    for t in POISSON1_THRESHOLDS:
        if t > u:
            break
        k += 1
    return k


def event_weights(hashes, first: int, count: int):
    """NumPy uint8 array (events x replicas) of the weights of replicas first ... first + count - 1; equal to
    poisson_weight element by element."""
    np = _numpy()
    h = np.asarray([x for x in hashes], dtype=np.uint64)[:, None]
    r1 = (np.arange(first, first + count, dtype=np.uint64) + np.uint64(1))[None, :]
    with np.errstate(over="ignore"):
        s = h + r1 * np.uint64(GOLDEN)
        z = (s ^ (s >> np.uint64(30))) * np.uint64(MIX1)
        z = (z ^ (z >> np.uint64(27))) * np.uint64(MIX2)
    z ^= z >> np.uint64(31)
    u = z >> np.uint64(11)
    thresholds = np.asarray(POISSON1_THRESHOLDS, dtype=np.uint64)
    return np.searchsorted(thresholds, u, side="right").astype(np.uint8)


# ----------------------------------------------------------------------------- input
def _no_duplicate_keys(pairs):
    keys = [k for k, _ in pairs]
    dup = sorted({k for k in keys if keys.count(k) > 1})
    if dup:
        raise BootstrapError(f"repeated JSON key(s): {', '.join(dup)}")
    return dict(pairs)


def _no_constant(name: str):
    raise BootstrapError(f"{name} is not a finite number")


def read_json(path: str):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh, object_pairs_hook=_no_duplicate_keys, parse_constant=_no_constant)
    except OSError as exc:
        raise BootstrapError(f"cannot read --input: {exc}") from None
    except ValueError as exc:
        if isinstance(exc, BootstrapError):
            raise
        raise BootstrapError(f"--input is not valid JSON: {exc}") from None


def _finite(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _replica_range(first, count) -> tuple[int, int]:
    if isinstance(first, bool) or not isinstance(first, int) or not 0 <= first <= MAX_FIRST_REPLICA:
        raise BootstrapError(f"--first-replica must be an integer in [0, {MAX_FIRST_REPLICA}]")
    if isinstance(count, bool) or not isinstance(count, int) or not MIN_REPLICAS <= count <= MAX_REPLICAS:
        raise BootstrapError(f"--replicas must be an integer in [{MIN_REPLICAS}, {MAX_REPLICAS}] (partition larger "
                             "ranges with --first-replica)")
    return first, count


def event_keys(ctx, scheme: dict, events) -> list[int]:
    """Check the key conditions (reject) and return each event's hash."""
    if not isinstance(events, list) or not events:
        raise BootstrapError("events must be a non-empty list")
    if not all(isinstance(e, dict) for e in events):
        raise BootstrapError("every event must be an object")
    missing_roles = keys_missing_roles(scheme)
    values = [key_values(scheme, e, i) for i, e in enumerate(events)]
    bad = [i for i, v in enumerate(values) if v is None]
    mixed = mixed_type_roles(scheme, values)
    ctx.check("event-keys-declared", not missing_roles and not bad and not mixed,
              evidence={"scope": scheme["scope"], "kind": scheme["kind"], "roles": scheme["roles"],
                        "missing_roles": missing_roles, "events_without_key": len(bad),
                        "roles_with_mixed_types": mixed},
              message=(f"the scheme lacks the key roles {missing_roles}" if missing_roles else
                       f"{len(bad)} event(s) (first at position {bad[0]}) lack an acceptable value for a declared key "
                       "field (an integer, a canonical decimal string, or a non-numeric string without control "
                       "characters; strings such as '007' or '+5' are ambiguous)" if bad else
                       f"the key roles {mixed} hold integers for some events and non-numeric strings for others: one "
                       "role must have one type within an input"))
    texts = [key_bytes(scheme, cast(list, v)) for v in values]   # a None key was rejected above
    seen: dict[bytes, int] = {}
    dups = []
    for i, t in enumerate(texts):
        if t in seen:
            dups.append((seen[t], i))
        else:
            seen[t] = i
    ctx.check("event-keys-unique", not dups, evidence={"duplicates": len(dups)},
              message=f"{len(dups)} duplicate event key(s) (first: positions {dups[0] if dups else None}); each event "
                      "must have one key and appear once")
    return [int.from_bytes(hashlib.blake2b(t, digest_size=8).digest(), "little") for t in texts]


def load_measurements(raw, channels: set, values: set) -> list[dict]:
    if not isinstance(raw, list) or len(raw) < 2:
        raise BootstrapError("measurements must be a list of at least two measurements")
    out, names = [], set()
    for m in raw:
        if not isinstance(m, dict):
            raise BootstrapError("every measurement must be an object")
        name = _text(m.get("name"), "measurement name")
        if name in names:
            raise BootstrapError(f"measurement {name!r} appears twice")
        names.add(name)
        stat = cast(str, m.get("statistic"))   # a non-text is not a key below: rejected
        need = {"sum": ("channel",), "mean": ("channel", "value"), "ratio": ("numerator", "denominator")}.get(stat)
        if need is None:
            raise BootstrapError(f"measurement {name!r}: statistic must be one of {', '.join(STATISTICS)}")
        extra = set(m) - {"name", "statistic"} - set(need)
        if extra:
            raise BootstrapError(f"measurement {name!r}: unknown fields {sorted(extra)} for statistic {stat}")
        for f in need:
            ref = _text(m.get(f), f"measurement {name!r} {f}")
            pool = values if f == "value" else channels
            if ref not in pool:
                raise BootstrapError(f"measurement {name!r}: {f} {ref!r} is not a {'value' if f == 'value' else 'channel'}"
                                     " of any event")
        out.append({k: m[k] for k in ("name", "statistic") + need})
    return out


def load_events(events) -> tuple[set, set]:
    channels, values = set(), set()
    for i, e in enumerate(events):
        extra = set(e) - {"key", "channels", "values"}
        if extra:
            raise BootstrapError(f"event {i}: unknown fields {sorted(extra)}")
        ch = e.get("channels", {})
        val = e.get("values", {})
        if not isinstance(ch, dict) or not isinstance(val, dict):
            raise BootstrapError(f"event {i}: channels and values must be objects")
        for k, v in list(ch.items()) + list(val.items()):
            if not _finite(v):
                raise BootstrapError(f"event {i}: {k!r} must be a finite number")
        channels |= set(ch)
        values |= set(val)
    return channels, values


# ----------------------------------------------------------------------------- statistics
def accumulator_columns(measurements: list[dict]) -> list[tuple]:
    """The linear sums each statistic needs: ("channel", c) = sum w a_c, ("product", c, x) = sum w a_c x."""
    cols: list[tuple] = []
    for m in measurements:
        need_by_statistic: dict[str, list[tuple]] = {
            "sum": [("channel", m.get("channel"))],
            "mean": [("channel", m.get("channel")), ("product", m.get("channel"), m.get("value"))],
            "ratio": [("channel", m.get("numerator")), ("channel", m.get("denominator"))]}
        need = need_by_statistic[m["statistic"]]
        cols += [c for c in need if c not in cols]
    return cols


def column_matrix(events, cols, measurements):
    """NumPy (events x columns) matrix of contributions; a mean needs the value of every event in its channel."""
    np = _numpy()
    a = np.zeros((len(events), len(cols)))
    for j, col in enumerate(cols):
        for i, e in enumerate(events):
            c = e.get("channels", {}).get(col[1], 0.0)
            if col[0] == "channel":
                a[i, j] = c
            elif c != 0.0:
                x = e.get("values", {}).get(col[2])
                if x is None:
                    raise BootstrapError(f"event {i} enters channel {col[1]!r} but has no value {col[2]!r}, which the "
                                         "mean of that channel needs")
                a[i, j] = c * x
    return a


def replica_statistics(sums, cols, measurements):
    """(replicas x measurements) values from the (replicas x columns) sums; NaN where a mean or ratio is undefined
    (denominator 0)."""
    np = _numpy()
    sums = np.atleast_2d(np.asarray(sums, dtype=float))
    idx = {c: j for j, c in enumerate(cols)}
    out = np.empty((sums.shape[0], len(measurements)))
    with np.errstate(divide="ignore", invalid="ignore"):
        for k, m in enumerate(measurements):
            if m["statistic"] == "sum":
                out[:, k] = sums[:, idx[("channel", m["channel"])]]
            elif m["statistic"] == "mean":
                den = sums[:, idx[("channel", m["channel"])]]
                out[:, k] = np.where(den != 0, sums[:, idx[("product", m["channel"], m["value"])]] / den, np.nan)
            else:
                den = sums[:, idx[("channel", m["denominator"])]]
                out[:, k] = np.where(den != 0, sums[:, idx[("channel", m["numerator"])]] / den, np.nan)
    return out


def bootstrap_sums(hashes, a, first: int, count: int):
    """(replicas x columns) weighted sums sum_e w_er a_e, in blocks of events and replicas."""
    np = _numpy()
    out = np.zeros((count, a.shape[1]))
    hashes = list(hashes)
    for r0 in range(0, count, REPLICA_BLOCK):
        rn = min(REPLICA_BLOCK, count - r0)
        for e0 in range(0, len(hashes), EVENT_BLOCK):
            w = event_weights(hashes[e0:e0 + EVENT_BLOCK], first + r0, rn).astype(float)
            out[r0:r0 + rn] += w.T @ a[e0:e0 + EVENT_BLOCK]
    return out


def replica_covariance(values):
    """Covariance (ddof 1) of (replicas x measurements) values."""
    np = _numpy()
    v = np.asarray(values, dtype=float)
    return np.atleast_2d(np.cov(v, rowvar=False, ddof=1))


def correlation_matrix(cov):
    np = _numpy()
    sd = np.sqrt(np.diag(cov))
    with np.errstate(divide="ignore", invalid="ignore"):
        rho = cov / np.outer(sd, sd)
    np.fill_diagonal(rho, 1.0)
    return rho


def correlation_standard_errors(rho, replicas: int):
    """SE(rho_hat) ~ (1 - rho_hat^2) / sqrt(R), element by element (0 on the diagonal)."""
    np = _numpy()
    se = (1.0 - np.asarray(rho) ** 2) / math.sqrt(replicas)
    np.fill_diagonal(se, 0.0)
    return se


def replicas_needed(rho, tolerance: float) -> int:
    """The smallest R with (1 - rho^2) / sqrt(R) <= tolerance for every off-diagonal coefficient."""
    np = _numpy()
    r = np.asarray(rho, dtype=float)
    off = r[~np.eye(r.shape[0], dtype=bool)]
    worst = float(np.max(1.0 - off ** 2)) if off.size else 0.0
    return max(MIN_REPLICAS, math.ceil((worst / tolerance) ** 2)) if tolerance > 0 else MAX_REPLICAS + 1


def effective_events(a_col) -> float:
    """(sum a)^2 / sum a^2 over the events with a non-zero contribution: the event count for unit contributions."""
    np = _numpy()
    a_col = np.asarray(a_col, dtype=float)
    scale = float(np.max(np.abs(a_col))) if a_col.size else 0.0
    if not scale > 0:
        return 0.0
    if not math.isfinite(scale):
        raise BootstrapError("a channel contribution is not finite")
    b = a_col / scale  # scaled so that the squares cannot overflow
    s2 = float(np.sum(b ** 2))
    return float(np.sum(b)) ** 2 / s2


def _positive_definite(cov) -> tuple[bool, str | None]:
    try:
        _linalg.cholesky([list(map(float, row)) for row in cov], "bootstrap covariance", rel_tol=1e-10)
    except _linalg.LinAlgError as exc:
        return False, str(exc)
    return True, None


def summarize(ctx, values, names: list[str], replicas: int, nominal, extra: dict) -> dict:
    """The common output and the conditions replicas-defined, covariance-positive-definite and replicas-converged."""
    np = _numpy()
    values = np.asarray(values, dtype=float)
    undefined = int(np.sum(~np.all(np.isfinite(values), axis=1)))
    ctx.check("replicas-defined", undefined == 0, evidence={"undefined_replicas": undefined, "replicas": replicas},
              message=f"{undefined} of {replicas} replicas leave a measurement undefined (a mean or ratio with a zero "
                      "weighted denominator, or a non-finite replica value): the covariance is not computed; at such "
                      "low counts use a model-based covariance")
    out = {"measurements": names, "replicas": replicas, "nominal": nominal, **extra}
    if undefined:
        out.update(covariance=None, correlation=None)
        return out
    with np.errstate(over="ignore", invalid="ignore"):
        cov = replica_covariance(values)
    if not np.all(np.isfinite(cov)):
        raise BootstrapError("the replica covariance overflows double precision (contributions or replica values of "
                             "order 1e154 or more): rescale the measurements and rerun")
    sd = np.sqrt(np.diag(cov))
    if np.any(sd == 0):
        zero = [n for n, s in zip(names, sd) if s == 0]
        ctx.check("covariance-positive-definite", False, evidence={"constant_measurements": zero},
                  message=f"measurement(s) {zero} do not vary over the replicas: no correlation is defined")
        out.update(covariance=cov.tolist(), correlation=None, standard_errors=sd.tolist())
        return out
    rho = correlation_matrix(cov)
    pd_ok, why = _positive_definite(cov)
    max_abs = float(np.max(np.abs(rho[~np.eye(len(names), dtype=bool)])))
    ctx.check("covariance-positive-definite", pd_ok, evidence={"max_abs_correlation": max_abs, "replicas": replicas,
                                                                "measurements": len(names), "cholesky": why},
              message="the bootstrap covariance is not positive definite (a correlation of +-1, for example the same "
                      "measurement twice, or no more replicas than measurements); it is not repaired: drop the "
                      "duplicate or add replicas")
    se = correlation_standard_errors(rho, replicas)
    worst = float(np.max(se))
    tol = ctx.threshold("replicas-converged")
    needed = replicas_needed(rho, tol)
    ctx.check("replicas-converged", worst, evidence={"max_correlation_standard_error": worst, "replicas": replicas,
                                                     "replicas_needed": needed},
              message=f"the largest standard error of a correlation coefficient, (1 - rho^2)/sqrt(R) = {worst:.4g}, "
                      f"exceeds the tolerance {tol:g}: rerun with --replicas >= {needed} (or more replica ranges)")
    out.update(covariance=cov.tolist(), standard_errors=sd.tolist(), correlation=rho.tolist(),
               correlation_standard_errors=se.tolist(), correlation_tolerance=tol, replicas_needed=needed)
    return out


# ----------------------------------------------------------------------------- operations
def _context(op: str, options: dict):
    return applicability.Context(applicability.load(ENTRY, op), options, error=BootstrapError)


def op_weights(args, options: dict) -> dict:
    ctx = _context("weights", options)
    doc = read_json(args.input)
    if not isinstance(doc, dict) or set(doc) - {"scheme", "events"}:
        raise BootstrapError("weights input must be an object {scheme, events}")
    scheme = normalize_scheme(doc.get("scheme"))
    first, count = _replica_range(args.first_replica, args.replicas)
    events = doc.get("events")
    hashes = event_keys(ctx, scheme, events)
    if len(hashes) * count > MAX_PRINTED_WEIGHTS:
        raise BootstrapError(f"events x replicas must be at most {MAX_PRINTED_WEIGHTS:g} for printed weights (use "
                             "event_weights from Python, or fewer replicas per run with --first-replica)")
    rows = [{"key": e["key"] if "key" in e else {"position": i}, "hash": f"{h:016x}",
             "weights": [poisson_weight(h, first + j) for j in range(count)]}
            for i, (e, h) in enumerate(zip(cast(list, events), hashes))]   # event_keys rejected a non-list
    out = {"status": "ok", "operation": "weights", "scheme": scheme, "scheme_digest": scheme_digest(scheme),
           "first_replica": first, "replicas": count, "events": rows}
    return ctx.finish(out)


def op_correlate(args, options: dict) -> dict:
    ctx = _context("correlate", options)
    doc = read_json(args.input)
    if not isinstance(doc, dict) or set(doc) - {"scheme", "events", "measurements"}:
        raise BootstrapError("correlate input must be an object {scheme, events, measurements}")
    scheme = normalize_scheme(doc.get("scheme"))
    first, count = _replica_range(args.first_replica, args.replicas)
    events = doc.get("events")
    if not isinstance(events, list) or not events or not all(isinstance(e, dict) for e in events):
        raise BootstrapError("events must be a non-empty list of objects")
    channels, values = load_events(events)
    measurements = load_measurements(doc.get("measurements"), channels, values)
    hashes = event_keys(ctx, scheme, events)
    if len(hashes) * count > MAX_WEIGHT_DRAWS:
        raise BootstrapError(f"events x replicas must be at most {MAX_WEIGHT_DRAWS:g} per run: partition the replicas "
                             "with --first-replica and pass the replica values to covariance")
    np = _numpy()
    cols = accumulator_columns(measurements)
    a = column_matrix(events, cols, measurements)
    idx = {c: j for j, c in enumerate(cols)}
    with np.errstate(over="ignore", invalid="ignore"):
        col_sums = a.sum(axis=0)
        nominal_vals = replica_statistics(col_sums[None, :], cols, measurements)[0]
    names = [m["name"] for m in measurements]
    if not np.all(np.isfinite(col_sums)):
        raise BootstrapError("a channel or value sum overflows double precision (contributions of order 1e300 or "
                             "more): rescale the contributions and rerun")
    if not np.all(np.isfinite(nominal_vals)):
        bad = [n for n, v in zip(names, nominal_vals) if not np.isfinite(v)]
        raise BootstrapError(f"measurement(s) {bad} are undefined on the observed events (zero denominator)")
    counts, eff = {}, {}
    for m in measurements:
        chans = [m["channel"]] if m["statistic"] != "ratio" else [m["numerator"], m["denominator"]]
        col = [a[:, idx[("channel", c)]] for c in chans]
        counts[m["name"]] = min(int(np.count_nonzero(c)) for c in col)
        eff[m["name"]] = min(effective_events(c[c != 0]) for c in col)
    low = {n: v for n, v in eff.items() if v < ctx.threshold("bootstrap-counts-sufficient")}
    ctx.check("bootstrap-counts-sufficient", min(eff.values()), evidence={"effective_events": eff},
              message=f"measurement(s) {sorted(low)} have fewer effective events than the threshold: the bootstrap "
                      "covariance is a plug-in estimate conditional on the sample and unreliable there; use a "
                      "model-based covariance")
    sums = bootstrap_sums(hashes, a, first, count)
    vals = replica_statistics(sums, cols, measurements)
    exact = None
    if any(m["statistic"] == "sum" for m in measurements):
        with np.errstate(over="ignore", invalid="ignore"):  # an overflow is rejected in summarize
            gram = a.T @ a
        exact = [[float(gram[idx[("channel", mi["channel"])], idx[("channel", mj["channel"])]])
                  if mi["statistic"] == "sum" and mj["statistic"] == "sum" else None for mj in measurements]
                 for mi in measurements]
    extra = {"events": counts, "effective_events": eff, "exact_bootstrap_covariance": exact,
             "exact_bootstrap_covariance_note": "sum_e a_e b_e for pairs of sums (Var Poisson(1) = 1): the limit of "
                                                "the replica covariance as R grows; null for means and ratios"}
    res = summarize(ctx, vals, names, count, [float(v) for v in nominal_vals], extra)
    out = {"status": "ok", "operation": "correlate", "scheme": scheme, "scheme_digest": scheme_digest(scheme),
           "first_replica": first, **res}
    if args.emit_replicas:
        out["replica_values"] = [{"name": n, "scheme": scheme_declaration(scheme),
                                  "first_replica": first, "replicas": [float(x) for x in vals[:, k]],
                                  "nominal": float(nominal_vals[k]), "events": counts[n], "effective_events": eff[n]}
                                 for k, n in enumerate(names)]
    return ctx.finish(out)


def op_covariance(args, options: dict) -> dict:
    ctx = _context("covariance", options)
    doc = read_json(args.input)
    if not isinstance(doc, dict) or set(doc) - {"measurements", "chain"}:
        raise BootstrapError("covariance input must be an object {measurements, chain?}")
    if "chain" in doc and not isinstance(doc["chain"], str):
        raise BootstrapError("chain must be a text")
    raw = doc.get("measurements")
    if not isinstance(raw, list) or len(raw) < 2:
        raise BootstrapError("measurements must be a list of at least two measurements")
    names, digests, schemes, firsts, analyses, rows, nominal = [], [], [], [], [], [], []
    counts: dict[str, Any] = {}
    eff: dict[str, Any] = {}
    for m in raw:
        if not isinstance(m, dict):
            raise BootstrapError("every measurement must be an object")
        extra = set(m) - {"name", "analysis", "scheme", "first_replica", "replicas", "nominal", "events",
                          "effective_events"}
        if extra:
            raise BootstrapError(f"unknown measurement fields {sorted(extra)}")
        name = _text(m.get("name"), "measurement name")
        if name in names:
            raise BootstrapError(f"measurement {name!r} appears twice")
        names.append(name)
        analyses.append(_text(m.get("analysis", "default"), f"measurement {name!r} analysis"))
        sch = normalize_scheme(m.get("scheme"))
        schemes.append(sch)
        digests.append(scheme_digest(sch))
        first = m.get("first_replica")
        if isinstance(first, bool) or not isinstance(first, int) or first < 0:
            raise BootstrapError(f"measurement {name!r}: first_replica must be a non-negative integer")
        firsts.append(first)
        reps = m.get("replicas")
        if not isinstance(reps, list) or not MIN_REPLICAS <= len(reps) <= MAX_REPLICAS:
            raise BootstrapError(f"measurement {name!r}: replicas must be a list of {MIN_REPLICAS} to {MAX_REPLICAS} "
                                 "numbers")
        if any(x is not None and (isinstance(x, bool) or not isinstance(x, (int, float))) for x in reps):
            raise BootstrapError(f"measurement {name!r}: every replica value must be a number or null (undefined)")
        if any(x is not None and not math.isfinite(float(x)) for x in reps):
            raise BootstrapError(f"measurement {name!r}: a replica value is not finite (for example 1e400 overflows "
                                 "to infinity); mark an undefined replica with null")
        rows.append([math.nan if x is None else float(x) for x in reps])
        nom = m.get("nominal")
        if nom is not None and not _finite(nom):
            raise BootstrapError(f"measurement {name!r}: nominal must be a finite number")
        nominal.append(nom)
        for f, store in (("events", counts), ("effective_events", eff)):
            if f in m:
                if not _finite(m[f]) or m[f] < 0:
                    raise BootstrapError(f"measurement {name!r}: {f} must be a non-negative number")
                store[name] = m[f]
    same = len(set(digests)) == 1 and len(set(firsts)) == 1 and len({len(r) for r in rows}) == 1
    ctx.check("same-weight-scheme", same,
              evidence={"scheme_digests": sorted(set(digests)), "first_replicas": sorted(set(firsts)),
                        "replica_counts": sorted({len(r) for r in rows})},
              message="the measurements do not share one weight scheme and replica range (scheme digest, "
                      "first_replica, replica count): replicas of different weights are unrelated, their covariance "
                      "would be zero by construction")
    multi = len(set(analyses)) > 1
    ctx.check("scheme-scope", not (multi and schemes[0]["scope"] == "single-analysis"),
              evidence={"analyses": sorted(set(analyses)), "scope": schemes[0]["scope"]},
              message="a single-analysis scheme (seeded event index) cannot pair replicas across analyses: their event "
                      "indices differ; declare a cross-analysis scheme with event keys")
    ctx.check("weights-through-chain", evidence={"chain": doc.get("chain")})
    eff_known = {n: eff[n] if n in eff else counts[n] for n in names if n in eff or n in counts}
    not_given = [n for n in names if n not in eff_known]
    ctx.check("bootstrap-counts-sufficient", min(eff_known.values()) if eff_known else None,
              evidence={"effective_events": eff_known, "measurements_without_counts": not_given},
              message="a measurement has fewer effective events than the threshold: the bootstrap covariance is a "
                      "plug-in estimate conditional on the sample and unreliable there; use a model-based covariance")
    np = _numpy()
    vals = np.asarray(rows, dtype=float).T
    res = summarize(ctx, vals, names, vals.shape[0], nominal, {"analyses": dict(zip(names, analyses))})
    out = {"status": "ok", "operation": "covariance", "scheme": schemes[0], "scheme_digest": digests[0],
           "first_replica": firsts[0], **res}
    return ctx.finish(out)


RUNNERS = {"weights": op_weights, "correlate": op_correlate, "covariance": op_covariance}


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Poisson bootstrap with event-keyed weights: statistical covariance and "
                                            "correlation of measurements that share events (hep-statistics UNC-2).")
    sub = p.add_subparsers(dest="command", required=True)
    w = sub.add_parser("weights", help="Poisson(1) weights of each event for a replica range (standard library)")
    c = sub.add_parser("correlate", help="covariance and correlation from event-level input (NumPy)")
    v = sub.add_parser("covariance", help="covariance and correlation from replica values of one scheme (NumPy)")
    for g in (w, c, v):
        g.add_argument("--input", required=True, help="JSON input (module --help)")
    for g, default in ((w, 10), (c, DEFAULT_REPLICAS)):
        g.add_argument("--replicas", type=int, default=default, help=f"replica count R (default {default})")
        g.add_argument("--first-replica", type=int, default=0, help="index of the first replica (default 0)")
    c.add_argument("--emit-replicas", action="store_true", help="add the replica values in the form covariance reads")
    for g in (w, c, v):
        applicability.add_argument(g)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        options = applicability.read_options(args.applicability, BootstrapError)
        result = RUNNERS[args.command](args, options)
    except applicability.DeclarationMissing as exc:
        print(json.dumps({"label": LABEL, "status": "incomplete", "error": str(exc)}, indent=1))
        return 3
    except MissingDependency as exc:
        print(json.dumps({"label": LABEL, "status": "missing-dependency", "error": str(exc)}, indent=1))
        return 3
    except BootstrapError as exc:
        print(json.dumps({"label": LABEL, "status": "rejected", "error": str(exc)}, indent=1))
        return 2
    print(json.dumps({"label": LABEL, **result, "trace": trace.provenance()}, indent=1))
    from core.status import exit_code
    return exit_code(result["status"])


if __name__ == "__main__":
    sys.exit(main())

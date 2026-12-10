"""Test helpers for cutflow/1 (hep-statistics R10b): synthetic event sets and an independent reference aggregator.

The reference aggregator does not import contracts.cutflow: it walks each event down the step tree with plain loops,
so a document it writes is the oracle the validator must accept. Sums may be accumulated sequentially, in chunks
(chunk sums added at the end), or in emulated float32 (each partial sum rounded to single precision), to exercise the
tolerance of the sum rules. All numbers SYNTHETIC.
"""
from __future__ import annotations

import copy
import hashlib
import math
import random
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "skills" / "hep-measurement" / "assets" / "cutflow.synthetic.json"


def f32(x: float) -> float:
    return struct.unpack("f", struct.pack("f", x))[0]


def accumulate(values, mode: str = "sequential", chunk: int = 7) -> float:
    if mode == "float32":
        s = 0.0
        for v in values:
            s = f32(s + f32(v))
        return s
    if mode == "chunked":
        parts = [sum(values[i:i + chunk]) for i in range(0, len(values), chunk)]
        return sum(reversed(parts))
    s = 0.0
    for v in values:
        s += v
    return s


def chain_steps(names) -> list:
    """A linear chain: the first name is the root."""
    steps = [{"name": names[0], "kind": "initial", "parent": None, "definition": "all events"}]
    for prev, name in zip(names, names[1:]):
        steps.append({"name": name, "kind": "selection", "parent": prev, "definition": f"predicate {name}"})
    return steps


def random_events(rng: random.Random, steps, n: int, signed: bool = True, spread: float = 1.0) -> list:
    """Events with a root weight and one predicate (1 or 0) per non-root step; weights log-normal times a sign."""
    out = []
    for i in range(n):
        w = math.exp(rng.gauss(0.0, spread))
        if signed and rng.random() < 0.2:
            w = -w
        out.append({"key": i, "w": w, "pred": {s["name"]: int(rng.random() < 0.7) for s in steps if s["parent"]},
                    "step_w": {}})
    return out


def survivors(events, steps) -> dict:
    """{step: [(event, weight at the step)]} by the AND of predicates along the path (reference implementation)."""
    parent = {s["name"]: s["parent"] for s in steps}
    out = {}
    for s in steps:
        rows = []
        for e in events:
            node, ok = s["name"], True
            while parent[node] is not None:
                if e["pred"].get(node) != 1:
                    ok = False
                    break
                node = parent[node]
            if ok:
                node, w = s["name"], None
                while node is not None and w is None:
                    w = e["step_w"].get(node)
                    node = parent[node]
                rows.append((e, e["w"] if w is None else w))
        out[s["name"]] = rows
    return out


def aggregate(events, steps, weights: str = "signed", mode: str = "sequential", components: bool = True) -> dict:
    """yields of one sample from an event set (independent of contracts.cutflow)."""
    yields = {}
    for name, rows in survivors(events, steps).items():
        ws = [w for _, w in rows]
        entry = {"n": len(ws)}
        if weights != "unit":
            entry["sumw"] = accumulate(ws, mode)
            entry["sumw2"] = accumulate([w * w for w in ws], mode)
            if components:
                entry["n_pos"] = sum(1 for w in ws if w > 0)
                entry["n_neg"] = sum(1 for w in ws if w < 0)
                entry["sumw_pos"] = accumulate([w for w in ws if w > 0], mode)
                entry["sumw_neg"] = accumulate([-w for w in ws if w < 0], mode)
        yields[name] = entry
    return yields


def document(steps, samples, **extra) -> dict:
    doc = {"schema": "cutflow/1", "cutflow_id": "synthetic_test_cutflow", "required_extensions": [],
           "steps": copy.deepcopy(steps), "samples": samples}
    doc.update(extra)
    return doc


def mc_sample(name: str, yields: dict, weights: str = "signed", **extra) -> dict:
    s = {"name": name, "kind": "mc", "status_label": "synthetic", "weights": weights, "generator": "synthetic",
         "normalization": {"applied": False}, "yields": yields}
    s.update(extra)
    return s


def write_events(folder: Path, events, steps, name: str = "events.csv", step_weight_steps=(), empty=None) -> dict:
    """Write an event table (predicate flags) and return the events block naming it. empty: {(key, step)} cells left
    empty."""
    flag_steps = [s["name"] for s in steps if s["parent"]]
    cols = ["key", "w"] + [f"w_{s}" for s in step_weight_steps] + [f"f_{s}" for s in flag_steps]
    lines = [",".join(cols)]
    for e in events:
        row = [str(e["key"]), repr(e["w"])] + [repr(e["step_w"].get(s, e["w"])) for s in step_weight_steps]
        for s in flag_steps:
            row.append("" if empty and (e["key"], s) in empty else str(e["pred"][s]))
        lines.append(",".join(row))
    raw = ("\n".join(lines) + "\n").encode()
    (folder / name).write_bytes(raw)
    block = {"path": name, "sha256": hashlib.sha256(raw).hexdigest(), "format": "csv", "key_columns": ["key"],
             "weight_column": "w", "flag_semantics": "predicate", "flag_columns": {s: f"f_{s}" for s in flag_steps}}
    if step_weight_steps:
        block["step_weight_columns"] = {s: f"w_{s}" for s in step_weight_steps}
    return block

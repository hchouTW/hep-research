"""train_bdt.py of lane F2 against its parent: only declared differences. SYNTHETIC data.

Usage: compare_with_parent.py PARENT CHANGED REPORT.json [--jobs N] [--only TEXT] [--large]

Runs all cases of S2's compare_outputs.py and cases of its own for the reader, wrong configurations, the grid and samples above
importance_events. A case is one of
  same      exit code, stderr, every file and stdout equal, after the added fields are taken out of stdout
  refused   both refuse (exit 2); the text may differ, because the reader words it
  warned    the same but for one warning
  repaired  the parent ended in a traceback, the changed program in exit 2 without new files
Files that a failed run added are gone in the changed program and are not compared. Everything else is a fault, unless EXPECTED
names the case.
"""
import argparse
import base64
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "s2"))
import compare_outputs as base  # noqa: E402

ADDED_DEFAULTS = {"importance_events", "device"}
ADDED_FIELDS = ("tree_shap_events", "tree_shap_events_available", "tree_shap_standard_error", "tree_shap_carriers")
# accepted before and refused now, with the reason that goes into the changelog
EXPECTED = {
    "csv row with too many cells": "cells", "csv row with too few cells": "cells", "csv open quote": "quote", "csv needed column twice": "repeated",
    "npz long feature": "has 601 rows", "null label": "null", "null id": "null", "null key": "null", "one null id": "null",
    "split branches, ambiguous leaf": "ambiguous", "wrong missing_values 3 xgboost": "missing_values must map",
    "wrong missing_values 3 sklearn": "missing_values must map", "parquet folder, a part lacks the label": "has no column",
    "parquet folder, a part lacks the id": "has no column", "parquet folder, a part lacks the key": "has no column"}
# refused, or a traceback, before
ACCEPTED = {"csv byte-order mark", "null feature", "null column", "split branches, full name", "parquet folder, nulls and dictionaries", "parquet repeated column",
            "parquet folder, nulls in one class"}
WARNED = {"bytes as ids", "bytes as keys .npz", "bytes as keys .parquet"}  # the same, and a warning about the other tools
CORRECTED = {"float key and a tree for no reason": (b'"whole": "float32"', b'"whole": "float64"')}  # the type of the column is float64


def reader_cases():
    """name -> (suffix, function of the table that writes the file, configuration)."""
    import pyarrow as pa
    import pyarrow.parquet as parquet
    cases = {}

    def edit(name, suffix, change, **config):
        def write(path):
            table = base.events()
            table = change(table) or table
            base.write_table(table, path)
        cases[name] = (suffix, write, config)

    def arrow(name, columns, row_group=None, **config):
        def write(path):
            table = pa.table({**base.events(), **columns(base.events())})
            parquet.write_table(table, path, row_group_size=row_group)
        cases[name] = (".parquet", write, config)

    def lines(name, change, **config):
        def write(path):
            base.write_table(base.events(), path)
            rows = path.read_text(encoding="utf-8").split("\n")
            path.write_bytes("\n".join(change(rows) or rows).encode("utf-8"))
        cases[name] = (".csv", write, config)

    def put(name, values):
        return lambda t: t.update({name: values(t)})
    gaps = np.arange(600) % 7 == 0
    for suffix in (".npz", ".csv", ".parquet", ".root"):
        tree = {"tree": "events"} if suffix == ".root" else {}
        edit(f"nan feature {suffix}", suffix, put("f1", lambda t: np.where(gaps, np.nan, t["f1"])), **tree)
        edit(f"infinite feature {suffix}", suffix, put("f1", lambda t: np.where(gaps, np.inf, t["f1"])), **tree)
        edit(f"infinite feature sklearn {suffix}", suffix, put("f1", lambda t: np.where(gaps, -np.inf, t["f1"])), backend="sklearn", **tree)
        edit(f"too large for float32 {suffix}", suffix, put("f1", lambda t: np.where(gaps, 1e39, t["f1"])), **tree)
        edit(f"sentinel {suffix}", suffix, put("f1", lambda t: np.where(gaps, -999.9, t["f1"])), missing_values={"f1": -999.9}, **tree)
        edit(f"integer feature above 2^53 {suffix}", suffix, put("f1", lambda t: 2 ** 53 + 1 + 3 * np.arange(600)), **tree)
        edit(f"integer sentinel {suffix}", suffix, put("f1", lambda t: np.where(gaps, -999, np.round(9 * t["f1"]).astype(int))),
             missing_values={"f1": -999}, **tree)
        edit(f"ids and keys above 2^53 {suffix}", suffix, put("row", lambda t: 2 ** 60 + np.arange(600)), id="row", event_number="huge", **tree)
        edit(f"float label {suffix}", suffix, put("label", lambda t: t["label"].astype(float)), **tree)
        edit(f"nan label {suffix}", suffix, put("label", lambda t: np.where(gaps, np.nan, t["label"])), **tree)
        edit(f"negative zero as signal label {suffix}", suffix,
             put("label", lambda t: np.where(t["label"] == 1, np.where(gaps, 0.0, -0.0), 1.0)), signal_label=0, **tree)
        edit(f"nan weight {suffix}", suffix, put("w", lambda t: np.where(gaps, np.nan, t["w"])), **tree)
        edit(f"nan regression target {suffix}", suffix, put("energy", lambda t: np.where(gaps, np.nan, t["energy"])), task="regression",
             objective="rmse", label="energy", **tree)
        edit(f"float ids {suffix}", suffix, put("row", lambda t: np.arange(600) + 0.5), id="row", **tree)
        edit(f"feature is also key {suffix}", suffix, lambda t: None, features=["f0", "f1", "event"], **tree)
        edit(f"weight is also feature {suffix}", suffix, lambda t: None, features=["f0", "f1", "w"], **tree)
        edit(f"mass is also key {suffix}", suffix, lambda t: None, event_number=["run", "whole"], mass_column="whole", **tree)
        edit(f"repeated feature {suffix}", suffix, lambda t: None, features=["f0", "f1", "f0"], **tree)
        edit(f"repeated feature sklearn {suffix}", suffix, lambda t: None, features=["f0", "f1", "f0"], backend="sklearn", **tree)
        edit(f"single precision {suffix}", suffix, lambda t: {k: v.astype(np.float32) if v.dtype.kind == "f" else v for k, v in t.items()}, **tree)
        edit(f"empty table {suffix}", suffix, lambda t: {k: v[:0] for k, v in t.items()}, **tree)
    for suffix in (".npz", ".csv", ".parquet"):
        edit(f"text id {suffix}", suffix, put("row", lambda t: np.array([f" {i:05d} " for i in range(600)])), id="row", event_number="row", folds=2)
        edit(f"text class {suffix}", suffix, put("label", lambda t: np.where(t["label"] == 1, "1.0", "bkg")))
        edit(f"signal label is text {suffix}", suffix, lambda t: None, signal_label="signal")
        edit(f"flag label {suffix}", suffix, put("label", lambda t: t["label"] == 1), signal_label=True)
        edit(f"numbers as text {suffix}", suffix, lambda t: t.update({k: t[k].astype(str) for k in ("f0", "f1", "w", "mass")}), mass_column="mass")
        edit(f"flag feature {suffix}", suffix, lambda t: None, features=["f0", "flag"])
    edit("matrix feature", ".npz", put("f1", lambda t: np.column_stack([t["f1"]] * 2)))
    edit("matrix of one column", ".npz", put("f1", lambda t: t["f1"][:, None]))
    edit("matrix as key", ".npz", put("run", lambda t: np.column_stack([t["run"], t["event"]])), event_number="run")
    edit("scalar feature", ".npz", put("f1", lambda t: np.float64(3)))
    edit("complex feature", ".npz", put("f1", lambda t: t["f1"] + 1j))
    edit("npz long feature", ".npz", put("f1", lambda t: np.append(t["f1"], 1.0)))
    edit("npz short feature", ".npz", put("f1", lambda t: t["f1"][:-1]))
    edit("bytes as ids", ".npz", put("row", lambda t: np.array([b"e%d" % i for i in range(600)])), id="row")
    edit("bytes as keys .npz", ".npz", put("row", lambda t: np.array([b"%d" % i for i in range(600)])), event_number="row")
    edit("bytes as numbers", ".npz", put("f1", lambda t: t["f1"].astype("S25")))
    edit("half precision", ".npz", lambda t: {k: v.astype(np.float16) if k in ("f0", "f1") else v for k, v in t.items()})
    edit("unsigned integers", ".npz", lambda t: t.update(huge=(2 ** 63 + np.arange(600, dtype=np.uint64)), f1=2 ** 63 + np.arange(600, dtype=np.uint64)),
         event_number="huge")
    arrow("bytes as keys .parquet", lambda t: {"row": pa.array([b"%d" % i for i in range(600)])}, event_number="row")
    for name in ("f1", "w", "label", "row", "event", "mass"):
        what = {"f1": "feature", "w": "weight", "row": "id", "event": "key"}.get(name, name)
        arrow(f"null {what}", lambda t, name=name: {name: pa.array(t[name], mask=gaps)}, id="row", mass_column="mass")
    arrow("null regression target", lambda t: {"energy": pa.array(t["energy"], mask=gaps)}, task="regression", objective="rmse", label="energy")
    arrow("dictionary columns", lambda t: {"period": pa.array(t["period"]).dictionary_encode(), "label": pa.array(t["label"]).dictionary_encode(),
                                           "f1": pa.array(np.round(t["f1"], 1)).dictionary_encode()}, event_number=["period", "event"])
    arrow("small row groups", lambda t: {}, row_group=7, event_number=["period", "event"], id="row")
    arrow("list as key", lambda t: {"run": pa.array([[int(r), 1] for r in t["run"]])}, event_number=["run", "event"])
    arrow("list feature", lambda t: {"f1": pa.array([[1.0]] * 600)})
    arrow("decimal feature", lambda t: {"f1": pa.array(np.round(100 * t["f1"]).astype(int)).cast(pa.decimal128(38, 2))})
    arrow("date id", lambda t: {"row": pa.array(np.arange(600).astype("datetime64[D]"))}, id="row")
    arrow("null column", lambda t: {"f1": pa.nulls(600)})
    arrow("column that is not needed", lambda t: {"other": pa.array([{"a": 1}] * 600)})
    lines("csv row with too many cells", lambda r: r.__setitem__(5, r[5] + ",1"))
    lines("csv row with too few cells", lambda r: r.__setitem__(5, r[5].rsplit(",", 1)[0]))
    lines("csv blank line", lambda r: r.insert(5, ""))
    lines("csv repeated column", lambda r: r.__setitem__(0, r[0].replace("mass", "f0")), features=["f1", "f2"])
    lines("csv empty cell", lambda r: r.__setitem__(5, r[5].replace(r[5].split(",")[0], "", 1)))
    lines("csv spaces around numbers", lambda r: [r[0], *(",".join(f" {c} " for c in line.split(",")) if line else line for line in r[1:])])
    lines("csv carriage returns", lambda r: [line + "\r" if line else line for line in r])
    lines("csv byte-order mark", lambda r: r.__setitem__(0, "\ufeff" + r[0]))
    lines("csv blank lines at the end", lambda r: r.extend(["", ""]))
    lines("csv open quote", lambda r: [r[0] + ",note", *(line + (',"x' if i == 5 else ",x") if line else line for i, line in enumerate(r[1:]))])
    lines("csv needed column twice", lambda r: r.__setitem__(0, r[0].replace("mass", "f1")))
    lines("csv comma at the end of every row", lambda r: [r[0], *(line + "," if line else line for line in r[1:])])
    lines("csv loose quote", lambda r: [r[0] + ",note", *(line + ',"a"b' if line else line for line in r[1:])])
    lines("csv loose quote in a key", lambda r: [r[0] + ",note", *(line + f',"a"{i}' if line else line for i, line in enumerate(r[1:]))], event_number="note")
    lines("csv infinite spelled", lambda r: r.__setitem__(4, r[4].replace(r[4].split(",")[0], " -nan", 1)))
    edit("npz dates as ids", ".npz", put("row", lambda t: np.arange(600).astype("datetime64[s]")), id="row", event_number="row")
    edit("npz dates not needed", ".npz", put("row", lambda t: np.arange(600).astype("datetime64[s]")))
    edit("bytes as class", ".npz", put("label", lambda t: np.where(t["label"] == 1, b"s", b"b")), signal_label="b's'")
    arrow("dates and times as keys", lambda t: {"row": pa.array(np.arange(600).astype("datetime64[us]"))}, id="row", event_number="row")
    arrow("decimal weight and key", lambda t: {"w": pa.array(np.round(100 * t["w"]).astype(int)).cast(pa.decimal128(38, 2)),
                                               "row": pa.array(np.arange(600)).cast(pa.decimal128(38, 1))}, id="row", event_number="row")
    arrow("one null id", lambda t: {"row": pa.array(t["row"], mask=np.arange(600) == 5)}, id="row")

    def folder(name, hive=False, change=None, **config):
        def write(path):
            table = pa.table({**base.events(), **(change(base.events()) if change else {})})
            for number, start in enumerate(range(0, 600, 170)):
                part = path / (f"year={2020 + number % 2}/part-{number}.parquet" if hive else f"part-{number}.parquet")
                part.parent.mkdir(parents=True, exist_ok=True)
                parquet.write_table(table.slice(start, 170), part, row_group_size=60)
            (path / "_SUCCESS").write_text("")
        cases[name] = (".parquet", write, config)
    folder("parquet folder", id="row", mass_column="mass")
    folder("parquet folder, partitions", hive=True, features=["f0", "f1", "year"], event_number=["year", "event"])
    folder("parquet folder, nulls and dictionaries", change=lambda t: {"f1": pa.array(t["f1"], mask=gaps), "period": pa.array(t["period"]).dictionary_encode()},
           event_number=["period", "event"], features=["f1", "f2"])
    folder("parquet folder, absent column", features=["f0", "nothing"])

    def samples(name, change, **config):  # a part per class; change gives the columns of the background part
        def write(path):
            path.mkdir()
            table = base.events()
            signal = table["label"] == 1
            parquet.write_table(pa.table({k: v[signal] for k, v in table.items()}), path / "a.parquet")
            parquet.write_table(pa.table(change({k: v[~signal] for k, v in table.items()})), path / "b.parquet")
        cases[f"parquet folder, {name}"] = (".parquet", write, config)
    for what, column in (("feature", "f1"), ("weight", "w"), ("key", "event"), ("id", "row"), ("label", "label")):
        samples(f"a part lacks the {what}", lambda t, column=column: {k: v for k, v in t.items() if k != column}, id="row")
    samples("a part lacks a column that is not needed", lambda t: {k: v for k, v in t.items() if k != "mass"})
    samples("a type per part", lambda t: {**t, "f1": t["f1"].astype(np.float32)}, id="row")
    samples("nulls in one class", lambda t: {**t, "f1": pa.nulls(len(t["f1"]))})

    def late(tree, features):
        source = Path(__file__).resolve().parents[5] / "tests/skills/hep_ml/fixtures/late_branch.root.b64"
        cases[f"late branch, {tree}, {features[0]} first"] = (".root", lambda path: path.write_bytes(base64.b64decode(source.read_text())), {
            "tree": tree, "features": features, "event_number": "event", "folds": 2, "missing_values": {}, "units": {}})
    for tree in ("one", "twenty"):
        late(tree, ["f0", "late"])
        late(tree, ["late", "f0"])

    def twice(path):
        table = pa.table(base.events())
        parquet.write_table(table.append_column("mass", table["mass"]), path)
    cases["parquet repeated column"] = (".parquet", twice, {})

    def split(name, tree, features):
        source = Path(__file__).resolve().parents[5] / "tests/skills/hep_ml/fixtures/split_branches.root.b64"
        cases[f"split branches, {name}"] = (".root", lambda path: path.write_bytes(base64.b64decode(source.read_text())), {
            "tree": tree, "features": features, "label": "y", "weight": "w", "event_number": "evt", "folds": 3, "missing_values": {}, "units": {}})
    split("leaf", "one", ["pt", "eta"])
    split("leaf with a dot", "one", ["jet.pt", "pt"])
    split("leaf beside a branch", "top", ["pt", "eta"])
    split("full name", "one", ["vec/pt", "jet./jet.pt"])
    split("ambiguous leaf", "two", ["pt", "eta"])

    def rntuple(path):
        import uproot
        table = {k: v for k, v in base.events().items() if v.dtype.kind != "U"}
        with uproot.recreate(path) as out:
            out.mkrntuple("events", {**table, "jet.pt": table["f1"]})
    cases["rntuple, name with a dot"] = (".root", rntuple, {"tree": "events", "features": ["f0", "jet.pt"]})
    cases["csv no text"] = (".csv", lambda path: path.write_bytes(bytes(range(256)) * 9), {})
    for suffix in (".npz", ".csv", ".parquet", ".root"):
        cases[f"no file {suffix}"] = (suffix, lambda path: None, {"tree": "events"})
        cases[f"damaged file {suffix}"] = (suffix, lambda path: path.write_bytes(b"\x93\x00abc" * 99), {"tree": "events"})
    edit("no such tree", ".root", lambda t: None, tree="nothing")
    edit("tree is no text", ".root", lambda t: None, tree=[1])
    edit("tree named for another format", ".npz", lambda t: None, tree="events")
    edit("float key and a tree for no reason", ".npz", lambda t: None, tree="events", event_number="whole")
    edit("missing_values is an empty list", ".npz", lambda t: None, missing_values=[])
    for suffix in (".npz", ".parquet"):
        edit(f"nan mass {suffix}", suffix, put("mass", lambda t: np.where(gaps, np.nan, t["mass"])), mass_column="mass")
    return cases


NAN = float("nan")
WRONG = {
    "seed": [NAN, 1e999, "x", None, [1]], "n_threads": [NAN, "x", None], "early_stopping_rounds": [NAN, "x", None],
    "units": [{"f0": NAN}], "missing_values": [{"f0": NAN}, {"f0": "x"}, {"f0": None}, [1], None], "asimov_scale": ["x", None],
    "validation_fraction": ["x", None, NAN], "working_point_efficiencies": [["x"], [None], 3], "label": [["label"], 3, ""], "weight": [["w"], None],
    "id": [["row"], 3], "mass_column": [["mass"], 3], "event_number": [None, 3, [], [["event"]]], "signal_label": [None, {}, NAN, "x"],
    "tree_method": ["quick", None, 3], "features": [["f0", "f[1]"], ["f0", 3]],
    "hyperparameters": [{"max_depth": ["x"]}, {"max_depth": [None]}, {"learning_rate": [NAN]}, {"subsample": [-1]}, {"n_estimators": [-3]},
                        {"reg_lambda": [-5]}, {"max_depth": [-2]}, {"min_child_weight": [[1]]}],
    "model_format": [None, []], "class_balancing": [[]], "objective": [None], "folds": [2.0], "mass_bins": [None], "comment": [NAN]}


def configuration_cases():
    npz = (".npz", lambda path: base.write_table(base.events(), path))
    cases = {}
    for key, values in WRONG.items():
        for number, value in enumerate(values):
            for backend in ("xgboost", "sklearn"):
                cases[f"wrong {key} {number} {backend}"] = (*npz, {"objective": "asimov" if key == "asimov_scale" else "auc", "backend": backend,
                                                                   key: value})
    grid = {"max_depth": [2, 5], "learning_rate": [0.1, 0.4], "n_estimators": [5, 30]}
    for number, config in enumerate((
            {}, {"early_stopping_rounds": 2}, {"tree_method": "approx"}, {"tree_method": "exact"}, {"tree_method": "auto"}, {"seed": "7"},
            {"seed": 7.9, "hyperparameters": {**grid, "subsample": [0.5]}}, {"seed": -3}, {"n_threads": 2}, {"weight": "signed"},
            {"weight": "signed", "class_balancing": "equal-sum", "features": ["f0", "gappy", "coarse"], "missing_values": {"gappy": -999.0}},
            {"task": "regression", "objective": "rmse", "label": "energy", "early_stopping_rounds": 3},
            {"folds": 7, "hyperparameters": {"max_depth": [3, 3], "n_estimators": [9]}})):
        cases[f"grid {number}"] = (*npz, {"hyperparameters": grid, **config})
    return cases


def large_cases():
    """Above importance_events: groups of 10 events with common features, weights of both signs."""
    def write(path):
        rng, n = np.random.default_rng(4), 30_000
        table = base.events(n, 4)
        for name in ("f0", "f1", "f2"):
            table[name] = table[name] + np.repeat(rng.normal(size=n // 10), 10)
        base.write_table(table, path)
    common = {"weight": "signed", "event_number": ["run", "event"], "working_point_efficiencies": [0.5]}
    return {"large default": (".npz", write, common), "large all": (".npz", write, {**common, "importance_events": "all"}),
            "large grid": (".npz", write, {**common, "hyperparameters": {"max_depth": [2, 4], "n_estimators": [20, 60]}, "seed": 3})}


def without_additions(stdout: bytes, more=()):
    """stdout as the parent would write it."""
    try:
        out = json.loads(stdout)
    except ValueError:
        return stdout
    if "defaults_used" in out:
        out["defaults_used"] = [d for d in out["defaults_used"] if d not in ADDED_DEFAULTS]
    for name in (*ADDED_FIELDS, *more):
        out.get("importance", {}).pop(name, None)
    return (json.dumps(out, indent=1) + "\n").encode()


def without_warning(text: bytes) -> bytes:
    out = json.loads(text)
    if "warnings" in out:
        out["warnings"] = [w for w in out["warnings"] if "hold bytes" not in w]
    return json.dumps(out).encode()


def without_rule(result: dict) -> dict:
    """The result without the field "single_precision" of the preprocessing step (JN-7), also in the hash that the ml-artifact has of the summary."""
    summary = result.get("file run_summary.json", b"")
    plain, artifact = (re.sub(rb',\s*"single_precision": true', b"", text) for text in (summary, result.get("artifact", b"")))
    artifact = artifact.replace(hashlib.sha256(summary).hexdigest().encode(), hashlib.sha256(plain).hexdigest().encode())
    return {**result, **({"file run_summary.json": plain} if summary else {}), **({"artifact": artifact} if artifact else {})}


def verdict(name, parent, changed, earlier):
    """(kind, faults). earlier: files of a run before this one in the same folder."""
    changed = without_rule(changed)
    code, faults = (parent["exit code"], changed["exit code"]), []
    files = [{k: v for k, v in r.items() if k.startswith("file ")} for r in (parent, changed)]
    if code[1] != b"0" and (added := sorted(set(files[1]) - earlier)) and "split_report" not in changed["stdout"].decode():
        faults.append(f"new files after exit {code[1].decode()}: {added}")
    if changed["stderr"].startswith(b"traceback"):
        faults.append(changed["stderr"].decode()[-300:])
    if name in ACCEPTED:
        return "now accepted", faults if code[0] != b"0" and code[1] == b"0" else [*faults, "not accepted"]
    if name in CORRECTED:
        texts = [r["stdout"] for r in (parent, changed)]
        good = texts[0].replace(*CORRECTED[name]) == without_additions(texts[1]) and texts[0].count(CORRECTED[name][0]) == 1
        return "corrected", faults if good else [*faults, "another difference than the declared one"]
    if parent["stderr"].startswith(b"traceback"):
        if code[1] == b"2":
            return "repaired", faults
        return "repaired", [*faults, f"exit {code[1].decode()} where the parent had {parent['stderr'][-200:]}"]
    if name in EXPECTED:
        text = json.loads(changed["stdout"]).get("error", "")
        return "now refused", faults if code[1] == b"2" and EXPECTED[name] in text else [*faults, f"expected {EXPECTED[name]!r}: {text}"]
    if code == (b"2", b"2"):
        same = parent["stdout"] == without_additions(changed["stdout"])
        return ("same" if same else "refused"), faults
    if name in WARNED:
        said = json.loads(changed["stdout"])
        good = sum("hold bytes" in w for w in said["warnings"]) == 1
        changed = {k: without_warning(v) if k == "stdout" or k == "file run_summary.json" else v for k, v in changed.items()}
        parent = {k: without_warning(v) if k == "stdout" or k == "file run_summary.json" else v for k, v in parent.items()}
        files = [{k: v for k, v in r.items() if k.startswith("file ")} for r in (parent, changed)]
        faults += [] if good else ["no warning"]
    more = ("tree_shap_mean_abs", "note") if name in ("large default", "large grid") else ()
    pairs = {"stdout": (without_additions(parent["stdout"], more), without_additions(changed["stdout"], more)),
             **{k: (parent.get(k), changed.get(k)) for k in ("exit code", "stderr", "writer output", "artifact")}}
    if code[0] == b"0":
        pairs.update({k: (files[0].get(k), files[1].get(k)) for k in set(files[0]) | set(files[1])})
    faults += [d for k, (a, b) in pairs.items() if a != b for d in base.differences({k: a or b""}, {k: b or b""})]
    return "warned" if name in WARNED else "same", faults


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("parent", type=Path)
    ap.add_argument("changed", type=Path)
    ap.add_argument("report", type=Path)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--only", default="")
    args = ap.parse_args()
    os.environ.update({k: "1" for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS")})
    parent, changed = args.parent.resolve(), args.changed.resolve()
    work = {}
    for name, case in base.all_cases().items():
        work["s2: " + name] = (case, lambda path, case=case: base.write_table({**base.events(), **case["columns"]}, path))
    for name, (suffix, write, config) in {**reader_cases(), **configuration_cases(), **large_cases()}.items():
        policy = "drop" if name.startswith("large grid") else "abs-train-signed-eval"
        work[name] = ({"policy": policy, "suffix": suffix, "config": {**base.BASE_CONFIG, **config}, "hidden": None, "before": None,
                       "arguments": [], "columns": {}}, write)
    work = {k: v for k, v in work.items() if args.only in k}

    def one(item):
        number, (name, (case, write)) = item
        with tempfile.TemporaryDirectory() as top:
            folder = Path(top)
            write(folder / f"events{case['suffix']}")
            (folder / "config.json").write_text(json.dumps(case["config"]))
            (folder / "before.json").write_text(json.dumps({**base.BASE_CONFIG, **(case["before"] or {})}))
            for module in case["hidden"] or []:
                (folder / "hidden").mkdir(exist_ok=True)
                (folder / "hidden" / f"{module}.py").write_text(base.HIDDEN)
            earlier = set()
            if case["before"] is not None:
                base.run_program(changed, folder, case, "before.json")
                earlier = {f"file {k}" for k in base.snapshot(folder / "out")}
                shutil.rmtree(folder / "out")
            a, b = base.one_state(parent, folder, case), base.one_state(changed, folder, case)
        kind, faults = verdict(name.removeprefix("s2: "), a, b, earlier)
        said = json.loads(b["stdout"] or b"{}")
        return name, {"kind": kind, "exit_codes": [int(a["exit code"]), int(b["exit code"])], "faults": faults,
                      "message": said.get("error") or said.get("reason")}
    with ThreadPoolExecutor(args.jobs) as pool:
        runs = dict(pool.map(one, enumerate(work.items())))
    kinds = {}
    for r in runs.values():
        kinds[r["kind"]] = kinds.get(r["kind"], 0) + 1
    faulty = {k: r for k, r in runs.items() if r["faults"]}
    report = {"ok": not faulty and bool(runs), "cases": len(runs), "kinds": kinds, "faulty": faulty, "runs": runs}
    args.report.write_text(json.dumps(report, indent=1))
    print(json.dumps({k: v for k, v in report.items() if k != "runs"}, indent=1)[:9000])
    return int(not report["ok"])


if __name__ == "__main__":
    sys.exit(main())

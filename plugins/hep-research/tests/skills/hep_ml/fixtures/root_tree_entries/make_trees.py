"""Writes trees.root and root_values.json with ROOT (not a test; run once: python make_trees.py, needs PyROOT and NumPy).

SYNTHETIC. trees.root holds three trees with 60 entries. In "all_longer" every branch got 30 more entries by TBranch::Fill, in "label_longer"
only the label did, in "plain" none did. root_values.json holds what ROOT reads from them: TTree::GetEntries, the entries of each branch,
and the columns as RDataFrame gives them. In the further entries signal and background are exchanged in x1, so that a training on them shows.

ROOT puts a time-based UUID into the file header and into the top directory; its last six bytes come from the network address of the machine.
Both copies are overwritten with zeros, because the file is published. Readers do not use them."""
import json
import struct
from pathlib import Path

import numpy as np
import ROOT

ENTRIES, FURTHER = 60, 30
KINDS = {"event": "L", "label": "L", "weight": "D", "mass": "D", "x1": "D", "x2": "D"}


def write(name, longer):
    rng = np.random.default_rng(5)
    tree = ROOT.TTree(name, "SYNTHETIC")
    cell = {key: np.zeros(1, np.int64 if kind == "L" else np.float64) for key, kind in KINDS.items()}
    branches = {key: tree.Branch(key, cell[key], f"{key}/{kind}", 256) for key, kind in KINDS.items()}
    for i in range(ENTRIES + FURTHER):
        label = i % 2
        shift = 1.0 if i < ENTRIES else -3.0
        row = {"event": 1000 + i, "label": label, "weight": 1.0 + rng.random(), "mass": rng.normal(5.0), "x1": rng.normal(shift * label), "x2": rng.normal()}
        for key, value in row.items():
            cell[key][0] = value
            if i < ENTRIES or key in longer:
                branches[key].Fill()
        if i == ENTRIES - 1:
            tree.SetEntries(ENTRIES)
    tree.Write()


def clear_uuids(path):
    content = bytearray(path.read_bytes())
    begin, name_length = struct.unpack(">i", content[8:12])[0], struct.unpack(">i", content[28:32])[0]
    for place in (47, begin + name_length + 32):    # file header; top directory, after its dates, lengths and positions
        content[place:place + 16] = bytes(16)
    path.write_bytes(content)


def values(name):
    file = ROOT.TFile.Open("trees.root")
    tree = file.Get(name)
    columns = ROOT.RDataFrame(name, "trees.root").AsNumpy(list(KINDS))
    return {"entries": tree.GetEntries(), "branch_entries": {key: tree.GetBranch(key).GetEntries() for key in KINDS},
            "columns": {key: columns[key].tolist() for key in KINDS}}


if __name__ == "__main__":
    out = ROOT.TFile("trees.root", "RECREATE")
    write("all_longer", set(KINDS))
    write("label_longer", {"label"})
    write("plain", set())
    out.Close()
    clear_uuids(Path("trees.root"))
    found = {"root_version": ROOT.gROOT.GetVersion(), "trees": {name: values(name) for name in ("all_longer", "label_longer", "plain")}}
    Path("root_values.json").write_text(json.dumps(found) + "\n", encoding="utf-8")

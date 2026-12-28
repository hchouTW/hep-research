#!/usr/bin/env python3
"""The same draws as .npz, Parquet and ROOT list columns: equal p-values. Needs pyarrow, awkward and uproot. Run: list_columns.py"""
import contextlib
import io
import json
import sys
import tempfile
from pathlib import Path

import awkward
import numpy as np
import pyarrow
import pyarrow.parquet
import uproot

sys.path.insert(0, str(Path(__file__).resolve().parents[6] / "skills" / "hep-ml" / "scripts"))
import sbi_diagnostics as tool  # noqa: E402

rng = np.random.default_rng(1)
theta = rng.standard_normal(1000)
x = theta + rng.standard_normal(1000)
columns = {"truth": theta, "x": x, "draws": x[:, None] / 2 + np.sqrt(0.5) * rng.standard_normal((1000, 40))}
results = {}
with tempfile.TemporaryDirectory() as folder:
    np.savez(folder + "/e.npz", **columns)
    pyarrow.parquet.write_table(pyarrow.table({k: v.tolist() for k, v in columns.items()}), folder + "/e.parquet")
    with uproot.recreate(folder + "/e.root") as file:
        jagged = awkward.Array(columns["draws"].tolist())
        file.mktree("sims", {"truth": "float64", "x": "float64", "draws": "var * float64"})
        file["sims"].extend({"truth": theta, "x": x, "draws": jagged})
    for name, options in (("e.npz", []), ("e.parquet", []), ("e.root", ["--tree", "sims"])):
        text = io.StringIO()
        with contextlib.redirect_stdout(text):
            code = tool.main(["--estimates", f"{folder}/{name}", "--kind", "posterior", "--draws-are", "independent", "--data-columns", "x", *options])
        report = json.loads(text.getvalue())
        results[name[2:]] = [code, *(t["p_value"] for t in report.get("tests", [])), report.get("error")]
same = results["npz"] == results["parquet"] == results["root"]
print(json.dumps({"equal": same, "results": results}))
sys.exit(not same)

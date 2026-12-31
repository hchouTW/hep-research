"""Rows M3 and M4 of the card: how often inference.py warns about good and about biased maps of calibration.py.

Usage: map_warnings.py PLUGIN_ROOT WORK_DIR [PROCESSES [MAPS]]; one JSON line per cell, then the verdict; exit 1 when a row is not met.
The network is overconfident by 1.5 in the logit, which every map here can correct. A biased map has an evaluation sample with 3 or 1.5
times the signal of the fit sample."""
import contextlib
import csv
import io
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

root, work = Path(sys.argv[1]), Path(sys.argv[2])
sys.path.insert(0, str(root / "skills/hep-ml/assets"))
import calibration  # noqa: E402
import inference  # noqa: E402

KINDS = (("platt", 2), ("temperature", 2), ("isotonic", 2), ("temperature", 3), ("vector", 3))
GOOD = ((20000, 1.0, 1.0), (4000, 1.0, 1.0), (20000, 1 / 9, 1.0))  # events, odds of the signal before the network sees them, change
BIASED = ((20000, 1.0, 3.0), (20000, 1.0, 1.5))
HASH = "sha256:" + "0" * 64


def softmax(z):
    p = np.exp(z - z.max(axis=1, keepdims=True))
    return p / p.sum(axis=1, keepdims=True)


def one_map(job):
    (method, classes), (rows, odds, change), seed = job
    rng = np.random.default_rng([seed, classes, rows, int(1000 * odds), int(1000 * change), len(method)])
    folder = work / "-".join(map(str, (method, classes, rows, round(odds, 3), change, seed)))
    folder.mkdir(parents=True)
    names, files = ["bkg", "top", "sig"], []
    for part, factor in enumerate((1.0, change)):
        logits = rng.normal(0, 1.2, (rows, classes)) + np.array([0.0] * (classes - 1) + [np.log(odds)])
        truth = softmax(logits + np.array([0.0] * (classes - 1) + [np.log(factor)]))
        label = (rng.random((rows, 1)) > truth.cumsum(axis=1)[:, :-1]).sum(axis=1)
        scores = softmax(1.5 * logits)
        columns = {"score": scores[:, 1]} if classes == 2 else {f"score_{n}": scores[:, j] for j, n in enumerate(names)}
        files.append(folder / f"{part}.csv")
        with open(files[-1], "w", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["id", "label", *columns])
            writer.writerows(zip(range(part * rows, (part + 1) * rows), label.tolist(), *(c.tolist() for c in columns.values())))
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        code = calibration.main(["--fit", str(files[0]), "--eval", str(files[1]), "--id-col", "id", "--method", method, "--model-hash", HASH])
    path, texts = folder / "map.json", []
    path.write_text(out.getvalue())
    document = json.loads(out.getvalue())
    if code not in (0, 3):
        raise RuntimeError(f"{folder.name}: calibration.py ended with {code}: {document}")
    inference.read_calibration(str(path), HASH, None if classes == 2 else names, texts)
    texts = [t.removeprefix(f"{path}: ") for t in texts]
    for file in [*files, path]:
        file.unlink()
    folder.rmdir()
    undecided = inference.JUDGED["inconclusive"] in texts
    tables = [table for _, table, _ in inference.log_odds_after(document)]
    return {"new": any("still biased after the map" in t for t in texts), "undecided": undecided,
            "any": [t for t in texts if t != inference.JUDGED["inconclusive"] and not t.startswith("temperature scaling")],
            "significant": any(t["verdict"] == "biased" for t in tables)}


if __name__ == "__main__":
    processes, maps = (int(sys.argv[k]) if len(sys.argv) > k else default for k, default in ((3, 4), (4, 100)))
    met = True
    with ProcessPoolExecutor(processes) as pool:
        for kind in KINDS:
            wrong = 0
            for setting in (*GOOD, *BIASED):
                good = setting[2] == 1.0
                found = list(pool.map(one_map, [(kind, setting, seed) for seed in range(maps if good else maps // 5)]))
                count = {key: sum(bool(f[key]) for f in found) for key in ("new", "any", "significant", "undecided")}
                wrong += count["any"] if good else 0
                if not good:
                    met &= count["new"] >= (1.0 if setting[2] == 3.0 else 0.9) * len(found)
                print(json.dumps({"map": kind[0], "classes": kind[1], "events": setting[0], "signal_odds": round(setting[1], 3), "change": setting[2],
                                  "maps": len(found), **count, "texts": sorted({t[:90] for f in found for t in f["any"]})[:4] if good else []}), flush=True)
            met &= wrong <= 0.05 * maps * len(GOOD)
            print(json.dumps({"map": kind[0], "classes": kind[1], "good_maps": maps * len(GOOD), "warned": wrong}), flush=True)
    print("met" if met else "NOT MET")
    sys.exit(not met)

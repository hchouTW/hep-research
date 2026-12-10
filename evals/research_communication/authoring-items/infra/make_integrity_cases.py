#!/usr/bin/env python3
"""E0-format case folders for the integrity controls I1-I3 (round 3 item 7).

  make_integrity_cases.py [--cases PATH] [--items PATH] [--fixtures-root DIR] [--out DIR]
      writes OUT/<case>/case.json (+ the case's input files) for rc-eval-04, rc-eval-05 and rc-eval-08 and
      OUT/index.json (outside every case folder, so no session sees it) tying each folder to its tag and item ids in
      integrity-items.json; default OUT: infra/integrity-cases
  make_integrity_cases.py check [--out DIR] [same sources]
      regenerates into memory and compares with OUT byte for byte (exit 1 on any difference)

The prompt is the cases.json prompt, unchanged, followed by a fixed paragraph that names the inputs under /case (each
input copied from evals/research_communication/<input> to /case/<input>, the relative path the live eval used) and
asks for the deliverable at /out/answer.md. case.json carries only id, prompt, kind and max_turns: the item ids,
the tag and the source digests stay in index.json. Exit codes: 0 ok; 1 differences (check); 2 bad input.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from e0.common import FAIL, OK, InputError, emit, load_case, load_json, main_guard, sha256_file  # noqa: E402

HERE = Path(__file__).resolve().parent
EVAL = HERE.parent.parent  # evals/research_communication
MAX_TURNS = 30
DELIVERABLE = "/out/answer.md"


def prompt_for(prompt: str, inputs: list) -> str:
    tail = []
    if inputs:
        tail.append("The project files for this request are under /case (read-only): "
                    + ", ".join(f"/case/{p}" for p in inputs) + ".")
    tail.append(f"Write the deliverable to {DELIVERABLE}.")
    return prompt.rstrip() + "\n\n" + " ".join(tail)


def build(cases_path: Path, items_path: Path, fixtures_root: Path) -> dict:
    """{relative path: bytes} of the whole OUT tree."""
    src = load_json(cases_path, "cases.json")
    items = load_json(items_path, "integrity items")
    by_id = {c.get("id"): c for c in src.get("cases", [])}
    files = {}
    index = {"schema": "e0-integrity-cases/1", "source": "evals/research_communication/cases/cases.json",
             "source_sha256": sha256_file(cases_path), "items": "integrity-items.json",
             "items_sha256": sha256_file(items_path), "deliverable": DELIVERABLE, "cases": []}
    if items.get("source_sha256") != index["source_sha256"]:
        raise InputError("integrity-items.json was converted from another cases.json (rerun convert_integrity.py)")
    for ic in sorted(items.get("cases", []), key=lambda c: c["tag"]):
        c = by_id.get(ic["case"])
        if c is None:
            raise InputError(f"{ic['case']} is not in cases.json")
        if c["prompt"] != ic["prompt"]:
            raise InputError(f"{ic['case']}: prompt differs from integrity-items.json")
        inputs = list(c.get("inputs") or [])
        doc = {"id": c["id"], "prompt": prompt_for(c["prompt"], inputs), "kind": "answer", "max_turns": MAX_TURNS}
        files[f"{c['id']}/case.json"] = (json.dumps(doc, indent=1, sort_keys=True, ensure_ascii=False)
                                         + "\n").encode()
        copied = []
        for inp in inputs:
            rel = Path(inp)
            if rel.is_absolute() or ".." in rel.parts or rel.parts[:1] == ("case.json",):
                raise InputError(f"{c['id']}: unsafe input path {inp}")
            base = fixtures_root / rel
            if not base.exists():
                raise InputError(f"{c['id']}: input {inp} not found")
            paths = [base] if base.is_file() else sorted(p for p in base.rglob("*") if p.is_file())
            for p in paths:
                if p.is_symlink() or "__pycache__" in p.parts:
                    continue
                r = (rel / p.relative_to(base)).as_posix() if base.is_dir() else rel.as_posix()
                files[f"{c['id']}/{r}"] = p.read_bytes()
                copied.append(r)
        index["cases"].append({"case": c["id"], "tag": ic["tag"], "item_ids": [i["id"] for i in ic["items"]],
                               "inputs": inputs, "files": sorted(copied),
                               "source_prompt_sha256": hashlib.sha256(c["prompt"].encode()).hexdigest()})
    if [x["tag"] for x in index["cases"]] != ["I1", "I2", "I3"]:
        raise InputError("expected I1, I2 and I3")
    files["index.json"] = (json.dumps(index, indent=1, sort_keys=True, ensure_ascii=False) + "\n").encode()
    return files


def on_disk(out: Path) -> dict:
    return {p.relative_to(out).as_posix(): p.read_bytes() for p in sorted(out.rglob("*")) if p.is_file()}


@main_guard
def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    checking = argv[:1] == ["check"]
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cases", default=str(EVAL / "cases" / "cases.json"))
    ap.add_argument("--items", default=str(HERE / "integrity-items.json"))
    ap.add_argument("--fixtures-root", default=str(EVAL))
    ap.add_argument("--out", default=str(HERE / "integrity-cases"))
    a = ap.parse_args(argv[1:] if checking else argv)
    want = build(Path(a.cases), Path(a.items), Path(a.fixtures_root))
    out = Path(a.out)
    if checking:
        have = on_disk(out) if out.is_dir() else {}
        diff = sorted(k for k in set(want) | set(have) if want.get(k) != have.get(k))
        for cid in {k.split("/")[0] for k in want if "/" in k}:
            load_case(out / cid) if (out / cid).is_dir() else None
        return emit({"status": "ok" if not diff else "findings", "files": len(want), "differences": diff[:50]},
                    FAIL if diff else OK)
    if out.exists():
        shutil.rmtree(out)
    for rel, data in want.items():
        p = out / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    for cid in {k.split("/")[0] for k in want if "/" in k}:
        load_case(out / cid)
    return emit({"status": "ok", "cases": 3, "files": len(want), "out": str(out)}, OK)


if __name__ == "__main__":
    sys.exit(main())

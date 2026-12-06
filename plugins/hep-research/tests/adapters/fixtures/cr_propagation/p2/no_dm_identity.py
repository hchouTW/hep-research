#!/usr/bin/env python3
"""Digests of the usine provider's translation, rendered initialisation files and run record for the no-dark-matter
cases of no-dm-cases.json (cr-flux-fits P2, provider usine 0.8.0, decisions.md escalation 74: a request without a
dark-matter source or a declared table translates and records bit-identically to 0.7.0).

The committed reference no-dm-identity-0.7.0.json was written by this script run against the plugin tree of
provider 0.7.0 (integration 27e791cb2, the p2 run worktree at 0b8d141f4, whose adapters/cr-propagation is unchanged
from it); tests/examples/test_pbar_dm_search.py runs it against the current tree and compares. The run name is fixed
(the provider's own name hashes the version). Rendering a transport with source abundances needs USINE's inputs folder
(fill_source_q reads the solar-system and atomic tables); without --data-dir those cases give the translation digest
only.

The record digest leaves out the run date and versions.plugin, the plugin release that wrote the record
(escalation 119, maintainer decision B, 2026-12-06); the reference was re-frozen with this script at the RC3 merge.

usage: no_dm_identity.py --plugin-root ROOT [--data-dir USINE_INPUTS] [--out FILE]
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUN_NAME = "pNODMREFERENCE00"


def _h(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def digests(root: Path, data_dir) -> dict:
    assets = root / "adapters" / "cr-propagation" / "assets"
    sys.path[:0] = [str(root), str(assets)]
    import usine_provider as prov   # noqa: E402
    import usine_translate as tr   # noqa: E402
    cases = json.loads((HERE / "no-dm-cases.json").read_text(encoding="utf-8"))["cases"]
    out = {}
    for case in cases:
        request, point = case["request"], case["point"]
        transport, notes = prov.transport_for(request, point)
        phi, mods = prov.run_options(point)
        spec = prov.point_spec(transport, RUN_NAME, request["observables"], phi, mods, prov.numerics(point),
                               prov.point_abundances(point))
        spec["substitutes"] = notes + spec["substitutes"]
        row = {"translation": _h(json.dumps(spec, sort_keys=True))}
        if data_dir or not spec.get("source_abundances"):
            if data_dir:
                tr.fill_source_q(spec, Path(data_dir))
            files = tr.render(spec, "<TOOL_HOME>/inputs", "<RUN_DIR>")
            row["files"] = {n: _h(t) for n, t in sorted(files.items())}
            result = {"ok": True, "exit_status": 1, "seconds": 1.0, "inputs": row["files"], "outputs": {},
                      "command": ["usine", "-l", "x", "y", "q", "0", "1", "1", "0"], "notes": [], "log_tail": "",
                      "usine_inputs": {}, "derived_inputs": {}}
            rec = tr.record(spec, result, Path("/nonexistent/usine"))
            rec["provenance"].pop("created")
            rec["versions"].pop("plugin")   # release metadata, not translation (escalation 119, maintainer B)
            row["record"] = _h(json.dumps(rec, sort_keys=True))
        out[case["name"]] = row
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--plugin-root", required=True, type=Path)
    ap.add_argument("--data-dir")
    ap.add_argument("--out", type=Path)
    a = ap.parse_args(argv)
    res = {"format": "p2-no-dm-identity/1", "digests": digests(a.plugin_root.resolve(), a.data_dir)}
    text = json.dumps(res, indent=1, sort_keys=True) + "\n"
    if a.out:
        a.out.write_text(text, encoding="utf-8")
    print(text, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())

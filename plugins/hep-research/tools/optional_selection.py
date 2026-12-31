#!/usr/bin/env python3
"""Which test modules each optional CI extra needs, from check-run records (tools/run_all_checks.py --out).

Usage: python3 tools/optional_selection.py generate --required DIR [DIR ...] --optional NAME=DIR [NAME=DIR ...]
                                                    [--out FILE] [--source TEXT]
       python3 tools/optional_selection.py verify --required DIR [DIR ...] --optional NAME=DIR [NAME=DIR ...]
                                                  [--form full|selected] [--selection FILE]

A test is unlocked by an extra when the required units runs (all shards, without the extra) skip it and the full
optional run with the extra installed does not. generate writes, per extra, the modules that hold unlocked tests
(the format of tools/optional_modules.json, read by run_all_checks.py --extra); verify fails when an unlocked test sits
in a module the selection does not list for that extra, so a run of only the selected modules would miss it. Both need
a full optional run (no --extra): a selective run cannot show what it did not run. It may be split
(--shard K/N, one record per shard): give NAME=DIR once per folder; the shards must all be there, planned from the same
module list and timings, and together have run every module exactly once.
verify --form selected is for pushes to main, where each extra runs only its listed modules: it wants one such run of
every listed extra, and refuses a full run, as the default (--form full) refuses a selective one.
Both forms, and generate, also read the skip reasons of the required runs: a module that skips a test and names a
package of an extra (PACKAGES) in the reason must be listed for it, even when the extra alone does not unlock the test.
This finds a new module on the push that brings it, from records that exist anyway.
What a selective run cannot show: a module whose reason names no package, and a test that runs in both environments
but behaves differently with the extra installed. The full optional suites of the weekly run find these, so a break of
an unlisted module by an installed extra shows up to a week later.
Exit 0 ok, 1 verify found an unlisted module, 2 bad input. Prints a JSON report.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SELECTION = ROOT / "tools" / "optional_modules.json"
NOTE = ("Test modules each optional CI extra needs (tests that the required jobs skip and the extra unlocks); "
        "run_all_checks.py --extra NAME runs only these on pull requests and pushes to main. Regenerate with "
        "tools/optional_selection.py generate from a weekly CI run; optional_selection.py verify checks it.")
# the names by which skip reasons call what an extra installs (its own packages and what they bring)
PACKAGES = {"pyhf": ("pyhf", "PyYAML"), "root-uproot": ("uproot", "awkward", "PyYAML"),
            "columnar": ("coffea", "pyarrow", "uproot", "awkward", "PyYAML"),
            "hepdata": ("hepdata_lib", "hepdata-validator", "PyYAML"), "torch-cpu": ("PyTorch", "torch", "torchvision"),
            "ROOT": ("ROOT", "PyROOT")}


class InputError(ValueError):
    """Bad usage or unreadable records (exit 2)."""


def unit_records(folder: Path) -> list[dict]:
    """The unittest check of every check-run-*.json under folder."""
    out = []
    for f in sorted(folder.rglob("check-run-*.json")):
        doc = json.loads(f.read_text(encoding="utf-8"))
        out += [c for c in doc.get("checks", []) if c.get("name") == "unittest"]
    if not out:
        raise InputError(f"{folder}: no check-run record with a unittest check")
    return out


def test_id(entry: str) -> str:
    """'name (module.Class.name): reason' -> 'name (module.Class.name)'."""
    head, sep, _ = entry.partition("): ")
    return head + ")" if sep else entry.split(": ", 1)[0]


def module_of(tid: str) -> str:
    m = re.search(r"\(([^()]*)\)$", tid)
    if not m:
        raise InputError(f"cannot read the module of skipped test {tid!r}")
    parts = m.group(1).split(".")
    return ".".join(parts[:-2]) if len(parts) > 2 and parts[-1] == tid.split(" ", 1)[0] else ".".join(parts[:-1])


def full_run_modules(records: list[dict], run: str = "optional run") -> set[str]:
    """The modules of a full run (of an extra, or of the required jobs): one unsharded record, or every shard of one split. Anything else (a selective
    run, a shard missing or present twice, shards of different plans, a module in none or in two) is refused."""
    plans = [u.get("plan") or {} for u in records]
    if any(p.get("extra") for p in plans):
        raise InputError(f"the {run} must be a full run (no --extra)")
    shards = sorted(str(p.get("shard", "1/1")) for p in plans)
    if shards != sorted(f"{k}/{len(plans)}" for k in range(1, len(plans) + 1)):
        raise InputError(f"the {run} must be a full run: one record, or each shard once; found shards {shards}")
    ran = [r["module"] for u in records for r in u["modules"]]
    if len(records) > 1:
        whole = plans[0].get("all_modules") or []
        if any(p.get("all_modules") != whole or p.get("timings_sha256") != plans[0].get("timings_sha256") for p in plans):
            raise InputError(f"the shards of the {run} were planned from different module lists or timings")
        if sorted(ran) != sorted(whole):
            lost, twice = sorted(set(whole) - set(ran)), sorted({m for m in ran if ran.count(m) > 1})
            raise InputError(f"the shards of the {run} are not a full run: not run {lost}, run twice {twice}")
    return set(ran)


def unlocked(required: list[dict], optional: list[dict]) -> dict[str, list[str]]:
    """{module: [test ids]} skipped in the required runs and not skipped in the full optional run."""
    ran = full_run_modules(optional)
    req_skip = {test_id(s) for u in required for s in u.get("skipped", [])}
    opt_skip = {test_id(s) for u in optional for s in u.get("skipped", [])}
    out: dict[str, list[str]] = {}
    for tid in sorted(req_skip - opt_skip):
        mod = module_of(tid)
        if mod in ran:
            out.setdefault(mod, []).append(tid)
    return out


def named(required: list[dict], extra: str) -> dict[str, list[str]]:
    """{module: [skip entries]}: the required runs skip a test there and the reason names a package of the extra."""
    words = "|".join(re.escape(w) for w in PACKAGES.get(extra, (extra,)))
    pattern = re.compile(rf"(?<![\w-])(?:{words})(?![\w-])", 0 if extra == "ROOT" else re.I)  # not the user root
    out: dict[str, list[str]] = {}
    for u in required:
        ran = {r["module"] for r in u["modules"]}
        for entry in u.get("skipped", []):
            place, _, reason = entry.partition("): ")
            if not pattern.search(reason):
                continue
            parts = place.partition("(")[2].partition(")")[0].split(".")  # module, class, test; less for a whole class
            module = next((m for n in range(len(parts), 0, -1) if (m := ".".join(parts[:n])) in ran), None)
            if module is None:
                raise InputError(f"cannot read the module of skipped test {entry!r}")
            out.setdefault(module, []).append(entry)
    return out


def check_selected(name: str, records: list[dict], listed: list[str]) -> None:
    """The run of an extra on a push: one record, of --extra NAME, with exactly the listed modules."""
    plans = [u.get("plan") or {} for u in records]
    if [p.get("extra") for p in plans] != [name]:
        raise InputError(f"{name}: one selective run (--extra {name}) expected, found {[p.get('extra') or 'full' for p in plans]}")
    ran = sorted(r["module"] for r in records[0]["modules"])
    if ran != sorted(listed):
        raise InputError(f"{name}: the run is not the listed modules: not run {sorted(set(listed) - set(ran))}, "
                         f"not listed {sorted(set(ran) - set(listed))}")


def parse_optional(items: list[str]) -> dict[str, list[Path]]:
    """{name: folders}; a name given more than once has one folder per shard."""
    out: dict[str, list[Path]] = {}
    for it in items:
        name, sep, path = it.partition("=")
        if not sep or not name or not path:
            raise InputError(f"--optional wants NAME=DIR, got {it!r}")
        out.setdefault(name, []).append(Path(path))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("generate", "verify"):
        p = sub.add_parser(name)
        p.add_argument("--required", nargs="+", type=Path, required=True, metavar="DIR")
        p.add_argument("--optional", nargs="+", required=True, metavar="NAME=DIR")
        if name == "generate":
            p.add_argument("--out", type=Path, metavar="FILE")
            p.add_argument("--source", default="", metavar="TEXT")
        else:
            p.add_argument("--selection", type=Path, default=SELECTION, metavar="FILE")
            p.add_argument("--form", choices=("full", "selected"), default="full",
                           help="full: full optional runs (weekly); selected: runs of the listed modules (pushes to main)")
    args = ap.parse_args(argv)
    try:
        required = [u for d in args.required for u in unit_records(d)]
        full_run_modules(required, "required run")  # a test only a missing shard skipped would look not unlocked
        optional = {name: [u for d in folders for u in unit_records(d)]
                    for name, folders in parse_optional(args.optional).items()}
        listed = {} if args.cmd == "generate" else json.loads(args.selection.read_text(encoding="utf-8")).get("extras", {})
        if args.cmd == "verify" and set(listed) - set(optional):
            raise InputError(f"no --optional run of the listed extras {sorted(set(listed) - set(optional))}")
        found: dict[str, dict[str, list[str]]] = {}
        for name, records in optional.items():
            if args.cmd == "verify" and args.form == "selected":
                check_selected(name, records, listed.get(name, []))
                found[name] = named(required, name)
            else:
                found[name] = named(required, name) | unlocked(required, records)
        if args.cmd == "generate":
            doc = {"note": NOTE, "source": args.source,
                   "extras": {name: sorted(mods) for name, mods in sorted(found.items())}}
            text = json.dumps(doc, indent=1) + "\n"
            if args.out:
                args.out.write_text(text, encoding="utf-8")
            print(json.dumps({"status": "ok", "extras": {k: len(v) for k, v in doc["extras"].items()}}, indent=1))
            return 0
    except (InputError, OSError, ValueError) as exc:
        print(json.dumps({"status": "rejected", "error": str(exc)}, indent=1))
        return 2
    missing = {name: {m: tests for m, tests in mods.items() if m not in listed.get(name, [])}
               for name, mods in found.items()}
    missing = {k: v for k, v in missing.items() if v}
    print(json.dumps({"status": "failed" if missing else "ok", "unlisted": missing,
                      "unlocked_modules": {k: sorted(v) for k, v in found.items()}}, indent=1))
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())

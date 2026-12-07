#!/usr/bin/env python3
"""Two-tier profile registry and profile validator.

Usage: python3 contracts/registry.py [--registry PATH] [--local PROFILE_DIR ...] [--strict-versions]
Exit 0 valid, 1 errors, 2 unreadable registry or an unknown or incomplete argument. Output: JSON report.

Checks: registry schema; duplicate IDs; registry/profile.json agreement; core and contracts
compatibility; required resources present; folder template; paths that escape the package
(including via symlinks); dependency existence and cycles; namespaced vocabulary extensions; one owner per
namespace across the registry and the local profiles (profile.namespace_collision);
capability claims backed by existing tests; retired skill names in related_skills (contracts.skill_names: an
error that points to migration with hep-research 0.16.x). Metadata is read; module content is not.
"""
from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from contracts import CONTRACTS_VERSION, skill_names  # noqa: E402
from contracts.schema import Report, validate  # noqa: E402
from contracts.resolve import namespace_owners  # noqa: E402
from contracts.semver import satisfies, valid_spec  # noqa: E402
from contracts.vocab import Vocabulary, declared_namespaces  # noqa: E402
from core import CORE_VERSION  # noqa: E402

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
TEMPLATES: dict[Any, dict[str, list[str]]] = {
    "experiment": {"required": ["profile.json", "index.md", "conventions.json", "modules", "datasets", "evidence", "benchmarks", "tests"],
                   "optional": ["scripts", "README.md"]},
    "theory-domain": {"required": ["profile.json", "index.md", "conventions.json", "models", "derivations", "predictions", "benchmarks", "evidence", "tests"],
                      "optional": ["scripts", "README.md"]},
    # a plugin-wide sourced reference (D13: the detector atlas): an evidence ledger, never bound by a project; or, from 3.24.0,
    # reference cases that cite other profiles' claims and hold none of their own (g4sim plan, Section 13.1)
    "reference": {"required": ["profile.json", "index.md", "conventions.json", "tests"],
                  "optional": ["README.md", "evidence", "cases", "coverage.json"]},
}
REGISTRY_BUDGET, INDEX_BUDGET = 3072, 4096
DEMONSTRATED = {"demonstrated-on-synthetic-data", "tested-in-declared-environment", "robust", "benchmarked"}


def _inside(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def check_profile_dir(pdir: Path, boundary: Path, rep: Report, where: str, expect: dict | None = None,
                      strict_versions: bool = False) -> dict | None:
    """Validate one profile folder. `boundary` is the directory nothing may escape."""
    if not _inside(pdir, boundary):
        rep.add("error", where, "profile.path_escapes", f"profile path {pdir} escapes {boundary}")
        return None
    pj = pdir / "profile.json"
    if not pj.is_file():
        rep.add("error", where, "profile.missing_resource", f"missing {pj}")
        return None
    try:
        prof = json.loads(pj.read_text(encoding="utf-8"))
    except ValueError as exc:
        rep.add("error", where, "profile.unreadable", f"{pj}: {exc}")
        return None
    if not isinstance(prof, dict):
        rep.add("error", where, "profile.unreadable", f"{pj}: expected a JSON object")
        return None
    pid = prof.get("id", "?")
    where = f"{where}<{pid}>"
    sub = validate(prof, "profile.json", Vocabulary())
    for f in sub.findings:
        rep.add(f.severity, f"{where}{f.path[1:]}", f.code, f.message)
    skill_names.check_profile(prof, rep, where)
    if expect:
        for k in ("id", "kind", "version"):
            if k in expect and prof.get(k) != expect[k]:
                rep.add("error", where, "registry.mismatch", f"registry {k}={expect[k]!r} but profile.json has {prof.get(k)!r}")
    comp = prof.get("compatible", {})
    for key, have in (("core", CORE_VERSION), ("contracts", CONTRACTS_VERSION)):
        spec = comp.get(key)
        if spec is None:
            continue
        if not valid_spec(spec):
            rep.add("error", f"{where}.compatible.{key}", "profile.bad_version_range", f"cannot parse {spec!r}")
        elif not satisfies(have, spec):
            rep.add("error", f"{where}.compatible.{key}", "profile.incompatible_version",
                    f"requires {key} {spec}, installed {key} is {have}; dependent work must not proceed")
    for name, rel in (prof.get("resources") or {}).items():
        target = pdir / rel
        if not _inside(target, pdir):
            rep.add("error", f"{where}.resources.{name}", "profile.path_escapes", f"resource '{rel}' escapes the profile folder")
        elif not target.exists():
            rep.add("error", f"{where}.resources.{name}", "profile.missing_resource", f"resource '{rel}' does not exist")
    tmpl = TEMPLATES.get(prof.get("kind"))
    if tmpl:
        present = {p.name for p in pdir.iterdir() if not p.name.startswith(".") and p.name != "__pycache__"}
        for need in tmpl["required"]:
            if need not in present:
                rep.add("error", where, "profile.template_violation", f"{prof['kind']} template requires '{need}'")
        for extra in sorted(present - set(tmpl["required"]) - set(tmpl["optional"])):
            rep.add("error", where, "profile.template_violation", f"'{extra}' is not part of the {prof['kind']} template")
        for p in pdir.rglob("*"):
            if p.is_symlink() and not _inside(p, pdir):
                rep.add("error", where, "profile.path_escapes", f"symlink {p.relative_to(pdir)} points outside the profile")
    idx = pdir / (prof.get("resources") or {}).get("index", "index.md")
    if idx.is_file() and idx.stat().st_size > INDEX_BUDGET:
        rep.add("warning", where, "budget.index", f"index.md is {idx.stat().st_size} B > {INDEX_BUDGET} B budget")
    for prob in _vocab_problems(prof):
        rep.add("error", f"{where}.vocabulary_extensions", "profile.vocab_namespace", prob)
    for i, cap in enumerate(prof.get("capabilities", [])):
        if cap.get("status") in DEMONSTRATED:
            tests = cap.get("tests") or []
            if not tests:
                rep.add("error", f"{where}.capabilities[{i}]", "profile.unbacked_capability",
                        f"capability '{cap.get('name')}' claims '{cap['status']}' without tests")
            for t in tests:
                # A test outside the profile folder may only be one of the plugin's own tests.
                if not (_inside(pdir / t, pdir) or _inside(pdir / t, PLUGIN_ROOT / "tests")):
                    rep.add("error", f"{where}.capabilities[{i}]", "profile.path_escapes", f"test '{t}' escapes the profile folder and the plugin tests")
                elif not (pdir / t).exists():
                    rep.add("error", f"{where}.capabilities[{i}]", "profile.unbacked_capability", f"test '{t}' does not exist")
    prof["_dir"] = str(pdir)
    return prof


def _vocab_problems(prof: dict) -> list[str]:
    v, out = Vocabulary(), []
    for name, terms in (prof.get("vocabulary_extensions") or {}).items():
        out += v.extend(name, terms, declared_namespaces(prof))
    return out


def find_cycles(profiles: dict[str, dict]) -> list[list[str]]:
    cycles, state = [], {}

    def visit(n, stack):
        state[n] = 1
        for d in profiles.get(n, {}).get("depends_on", []):
            if d not in profiles:
                continue
            if state.get(d) == 1:
                cycles.append(stack[stack.index(d):] + [d])
            elif d not in state:
                visit(d, stack + [d])
        state[n] = 2

    for n in sorted(profiles):
        if n not in state:
            visit(n, [n])
    return cycles


@dataclass
class RegistryLoad:
    """The outcome of loading the visible closure: profiles holds only profiles that loaded without an error of their
    own (usable); rejected maps every other loaded id to the error codes that keep it out; every_profile is the legacy
    {id: profile} of validate_registry, rejected ones included."""
    report: Report
    profiles: dict[str, dict]
    rejected: dict[str, list[str]]
    every_profile: dict[str, dict]


def validate_registry(registry_path: Path | None = None, local_dirs=(), package_root: Path | None = None,
                      strict_versions: bool = False) -> tuple[Report, dict]:
    """Validate the registry plus optional local profile folders. Returns (report, {id: profile}), every loaded
    profile included even when it has errors (the CLI's listing); consumers that use profiles call load_registry and
    take only its usable profiles. strict_versions: the stricter version policy."""
    res = load_registry(registry_path, local_dirs, package_root, strict_versions)
    return res.report, res.every_profile


def load_registry(registry_path: Path | None = None, local_dirs=(), package_root: Path | None = None,
                  strict_versions: bool = False) -> RegistryLoad:
    """Validate the registry plus optional local profile folders (the visible closure) and separate the usable
    profiles from the rejected ones: a profile with an error of its own (incompatible version, missing resource,
    namespace collision, missing or rejected dependency, ...) is rejected, never handed to a consumer."""
    registry_path = Path(registry_path or PLUGIN_ROOT / "profiles" / "registry.json")
    package_root = Path(package_root or registry_path.parent.parent)
    rep = Report()
    loaded: dict[str, Any] = {}
    reg = json.loads(registry_path.read_text(encoding="utf-8"))
    validate(reg, "registry.json", None, rep, "registry")
    if registry_path.stat().st_size > REGISTRY_BUDGET:
        rep.add("warning", "registry", "budget.registry", f"registry is {registry_path.stat().st_size} B > {REGISTRY_BUDGET} B budget")
    entries = [(e, registry_path.parent / e.get("path", ""), package_root, f"registry[{i}]")
               for i, e in enumerate(reg.get("profiles", []) if isinstance(reg, dict) else [])]
    unique = list(dict.fromkeys(Path(d).resolve() for d in local_dirs))  # one folder given twice is one profile
    entries += [(None, d, d, f"local[{i}]") for i, d in enumerate(unique)]
    rejected: dict[str, list[str]] = {}

    def reject(pid: str, code: str) -> None:
        if code not in rejected.setdefault(pid, []):
            rejected[pid].append(code)
    for expect, pdir, boundary, where in entries:
        before = len(rep.findings)
        prof = check_profile_dir(pdir, boundary, rep, where, expect, strict_versions)
        if prof is None or not isinstance(prof.get("id"), str):
            continue    # a missing or malformed id is already a schema finding
        if prof["id"] in loaded:
            # the first copy stays loaded (the listing companions read); the report error already stops every consumer
            rep.add("error", where, "registry.duplicate_id", f"duplicate profile id '{prof['id']}' (also at {loaded[prof['id']]['_dir']})")
            continue
        loaded[prof["id"]] = prof
        for f in rep.findings[before:]:
            if f.severity == "error":
                reject(prof["id"], f.code)
    for pid, prof in sorted(loaded.items()):
        for dep in prof.get("depends_on", []):
            if dep not in loaded:
                rep.add("error", pid, "profile.missing_dependency", f"depends on '{dep}', which is not registered")
                reject(pid, "profile.missing_dependency")
    for cyc in find_cycles(loaded):
        rep.add("error", cyc[0], "profile.dependency_cycle", "dependency cycle: " + " -> ".join(cyc))
        for pid in cyc:
            reject(pid, "profile.dependency_cycle")
    # namespace ownership over the visible closure (C13): each namespace has exactly one owner
    _, collisions = namespace_owners(loaded[k] for k in sorted(loaded))
    for c in collisions:
        rep.add("error", c["owners"][1], "profile.namespace_collision",
                f"namespace '{c['namespace']}' is declared by {c['owners']}: each namespace has exactly one owner")
        for pid in c["owners"]:
            reject(pid, "profile.namespace_collision")
    changed = True
    while changed:  # a profile that depends on a rejected one is rejected too
        changed = False
        for pid, prof in sorted(loaded.items()):
            if pid not in rejected and any(d in rejected for d in prof.get("depends_on", []) if isinstance(d, str)):
                reject(pid, "profile.dependency_rejected")
                changed = True
    usable = {k: v for k, v in loaded.items() if k not in rejected}
    return RegistryLoad(rep, usable, {k: rejected[k] for k in sorted(rejected)}, loaded)


def option_values(args: list[str], flag: str) -> list[str]:
    """Every value given after `flag`; ValueError when the flag ends the command line (a usage error, exit 2)."""
    if args and args[-1] == flag:
        raise ValueError(f"{flag} needs a value")
    return [args[i + 1] for i, a in enumerate(args) if a == flag]


VALUE_FLAGS, SWITCHES = ("--registry", "--local"), ("--strict-versions",)


def check_arguments(args: list[str]) -> None:
    """ValueError naming the first argument that is neither a known flag nor the value of one (a usage error,
    exit 2): an unknown flag such as validate.py's --profiles-from must not pass as a clean run."""
    i = 0
    while i < len(args):
        a = args[i]
        if a in VALUE_FLAGS:
            i += 2
            continue
        if a not in SWITCHES:
            kind = "option" if a.startswith("-") else "argument"
            raise ValueError(f"unknown {kind} '{a}' (accepted: --registry PATH, --local PROFILE_DIR, --strict-versions)")
        i += 1


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args in (["-h"], ["--help"]):
        print(__doc__)
        return 0
    try:
        reg = next((Path(v) for v in option_values(args, "--registry")), None)
        check_arguments(args)
        rep, loaded = validate_registry(reg, option_values(args, "--local"), strict_versions="--strict-versions" in args)
    except (OSError, ValueError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}))
        return 2
    print(json.dumps({**rep.as_dict(), "profiles": sorted(loaded)}, indent=1))
    return 0 if rep.ok else 1


if __name__ == "__main__":
    sys.exit(main())

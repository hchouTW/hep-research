#!/usr/bin/env python3
"""Enforce the layer directions (AST import scan plus text scan).

Allowed plugin-internal imports:
  core/       -> core (+ stdlib and the mandatory environment only)
  contracts/  -> contracts, core (+ stdlib and the mandatory environment only)
  skills/<s>/scripts -> core, contracts (never another skill)
  profiles/<p> -> core, contracts; another profile only if declared in depends_on
  adapters/<a> -> core, contracts
  examples/, tests/, tools/ -> anything
Text rules:
  - core/ code never references profiles/, adapters/ or skills/ paths.
  - Core skill text and code, core/ and contracts/ (fixtures excluded) contain no hard-coded
    profile IDs, evidence namespaces of registered profiles, or experiment names, except inside
    example blocks (<!-- example ... --> ... <!-- /example --> in Markdown;
    '# example-begin' ... '# example-end' in Python) or a whitelist entry.
  - No core schema requires a collider-only or AMS-only field.
  - Every module or package in core/ has a steward in core/OWNERS.json, and the steward is a skill name
    (contracts.skill_names.SKILLS).
Imports are read from the AST: static imports, relative imports resolved against the file's package, and
constant-string importlib.import_module() / __import__() calls and calls of import helpers (a function whose name ends
in "_import", such as _import or _plugin_import) with a plugin-internal dotted name; fixtures/ folders outside tests/
are not exempt.
Loads by file path (FUP4-LAYER): an existing .py file of the plugin named by a path expression (Path(__file__) or
__file__ with .parent, .parents[n], .resolve(), .with_name(), .joinpath(), os.path.dirname/join and / joins, also
through a module-level name bound to a path or a string), whatever consumes it (importlib.util.spec_from_file_location,
runpy.run_path, a subprocess), or a plugin-relative string ("skills/<s>/scripts/x.py") passed directly, or in a list,
to spec_from_file_location, run_path, SourceFileLoader or a subprocess call. A path in text (docstrings, messages) or
a string that only names a file (a registry entry, a provenance record) is not a load. Module-level names include
those bound inside module-level if / try blocks and path names imported from another plugin module
(from g4common import PLUGIN). A bare import (not a plugin-dotted name, not stdlib or the mandatory environment) that
resolves to a plugin file through the file's own folder or a folder added by sys.path.insert / sys.path.append is a
load too. Test code (any tests/ folder) and docs/ are not scanned for loads. Rules, each failing unless tools/layering_handoffs.json declares the pair
(loader, loaded, rule):
  - path-load: a load by file path whose target lies outside the components the import rules allow (another skill,
    an adapter from a skill, a skill from core/ or adapters/, ...);
  - upward-layer: an import or path load from a file of layer Lk of a file whose layer is above k;
  - domain-reuse: an L5 file loads another L5 file (gate 4: domain packages depend only on L0-L4 and the
    cross-cutting layer, plus declared data-format imports). Files of one adapter are one tool (Appendix A maps
    adapters/cr-propagation as one L5 item), so loads inside one adapter are exempt from the layer rules unless they
    go upward; a skill holds many tools and gets no such exemption.
Not resolved (limitations): paths built at run time (f-strings, loop variables, values read from files), names bound
only inside functions, a bare join() imported from os.path, string concatenation (str(root) + "/x.py") and subprocess
args= given as a keyword.
Layers come from the "layers" list of the same file (path or folder prefix, the longest match wins; files with no
entry get no layer check). Every "handoffs" entry needs loader, loaded, rule and a justification naming the spec
section or record; an entry that no longer matches a found load, or names a missing file, fails as stale-handoff,
and a malformed file or entry fails as handoff-entry.

Usage: python3 tools/check_layering.py [--root PLUGIN_ROOT]
Exit 0 clean, 1 violations. Output: JSON with file, line, rule, message per violation.
"""
from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from contracts.skill_names import SKILLS  # noqa: E402  (tools/ may import contracts)

MANDATORY = {"numpy", "scipy", "matplotlib", "sympy", "mpmath"}
INTERNAL = {"core", "contracts", "skills", "profiles", "adapters", "tools", "tests", "examples"}
EXPERIMENT_NAMES = (r"\b(AMS-?02|AMS|ATLAS|CMS|LHCb|ALICE|Belle(?:\s+II)?|BaBar|IceCube|Fermi-LAT|DAMPE|PAMELA|CALET|Super-?K(?:amiokande)?|DUNE|T2K|NOvA|XENONnT|LZ|KATRIN|Auger|HESS|H\.E\.S\.S|MAGIC|VERITAS|CTAO?|EIC|ePIC|"
                    r"NOMAD|OPERA|ICARUS|MINERvA|KM3NeT|ANTARES|Borexino|KamLAND|Daya\s+Bay|GERDA|CREAM|BESS|"
                    r"Telescope\s+Array|ZEUS|HERMES|BESIII|NA62|CLAS12|GlueX|Mu2e|CBM|"
                    r"MicroBooNE|HAWC|LHAASO|XENON1T)\b")
PROFILE_ID = r"\b(experiment|theory):[a-z0-9][a-z0-9-]*\b"
COLLIDER_OR_AMS_FIELDS = {"luminosity", "integrated_luminosity", "pileup", "trigger", "jets", "met", "rigidity",
                          "geomagnetic_cutoff", "abs_Z", "charge_sign", "ams_claims", "sqrt_s"}
MD_EXAMPLE = re.compile(r"<!--\s*example.*?<!--\s*/example\s*-->", re.S)
PY_EXAMPLE = re.compile(r"#\s*example-begin.*?#\s*example-end", re.S)


def component(rel: Path) -> tuple[str, str | None]:
    parts = rel.parts
    top = parts[0]
    if top == "skills" and len(parts) > 1:
        return "skills", parts[1]
    if top == "profiles" and len(parts) > 2:
        return "profiles", "/".join(parts[1:3])
    if top == "adapters" and len(parts) > 1:
        return "adapters", parts[1]
    return top, None


def nodes_of(tree: ast.AST) -> list[ast.AST]:
    """Every node of a tree in the order of ast.walk, listed once per tree: each file is read by several of the scans
    below, and the walk itself is most of their time."""
    nodes = getattr(tree, "_nodes_in_order", None)
    if nodes is None:
        nodes = tree._nodes_in_order = list(ast.walk(tree))
    return nodes


def imported_modules(tree: ast.AST, rel: Path | None = None):
    """(line, dotted module) for static imports, relative imports resolved against the file's package (rel, a path
    under the plugin root; a level that climbs above the top folder lands at the plugin root, where 'contracts' etc.
    live), and constant-string importlib.import_module(...) / __import__(...) calls."""
    package = list(rel.parent.parts if rel is not None else ())
    for node in nodes_of(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                yield node.lineno, a.name
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            yield node.lineno, node.module
        elif isinstance(node, ast.ImportFrom) and node.level > 0 and rel is not None:
            base = package[:max(len(package) - (node.level - 1), 0)]
            if node.module:
                yield node.lineno, ".".join(base + [node.module])
            else:
                for a in node.names:
                    yield node.lineno, ".".join(base + [a.name])
        elif isinstance(node, ast.Call) and node.args and isinstance(node.args[0], ast.Constant) \
                and isinstance(node.args[0].value, str) and not node.args[0].value.startswith("."):
            f = node.func
            name = f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else ""
            if name in ("import_module", "__import__"):
                yield node.lineno, node.args[0].value
            elif name.endswith("_import") and node.args[0].value.split(".")[0] in INTERNAL:
                yield node.lineno, node.args[0].value


HANDOFFS = "tools/layering_handoffs.json"
COMPONENT_RULES = ("core", "contracts", "skills", "profiles", "adapters")   # components with import rules
HANDOFF_RULES = ("path-load", "upward-layer", "domain-reuse")
LOADERS = {"spec_from_file_location", "run_path", "SourceFileLoader", "run", "Popen", "call", "check_call",
           "check_output"}   # calls whose plugin-relative string arguments are loads
PATH_CONSTANT = re.compile(r"(?:skills|adapters|profiles|core|contracts)/[A-Za-z0-9_./-]+\.py")
LAYER = re.compile(r"L([0-5])(?:-L([0-5]))?")


def _norm(parts: list[str]) -> tuple[str, ...] | None:
    out: list[str] = []
    for p in parts:
        if p in ("", "."):
            continue
        if p == "..":
            if not out:
                return None
            out.pop()
        else:
            out.append(p)
    return tuple(out)


def _path_value(node: ast.AST, rel: Path, env: dict):
    """A path expression evaluated relative to the plugin root: ('path', parts) for Path(__file__)-based values,
    ('str', text) for string constants, None when unknown or outside the plugin."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return ("str", node.value)
    if isinstance(node, ast.Name):
        if node.id == "__file__":
            return ("path", tuple(rel.parts))
        return env.get(node.id)
    if isinstance(node, ast.Call):
        f = node.func
        fname = f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else ""
        if fname in ("Path", "PurePath", "PosixPath", "abspath", "realpath", "normpath", "str", "fspath") \
                and len(node.args) == 1:
            v = _path_value(node.args[0], rel, env)
            return ("path", v[1]) if v and v[0] == "path" else None
        if fname == "dirname" and len(node.args) == 1:
            v = _path_value(node.args[0], rel, env)
            return ("path", v[1][:-1]) if v and v[0] == "path" and v[1] else None
        if fname == "join" and node.args and isinstance(f, ast.Attribute) and isinstance(f.value, ast.Attribute) \
                and f.value.attr == "path":
            vals = [_path_value(a, rel, env) for a in node.args]
            if vals[0] and vals[0][0] == "path" and all(v and v[0] == "str" for v in vals[1:]):
                parts = _norm(list(vals[0][1]) + [x for v in vals[1:] for x in v[1].split("/")])
                return ("path", parts) if parts is not None else None
            return None
        if isinstance(f, ast.Attribute):
            base = _path_value(f.value, rel, env)
            if not base or base[0] != "path":
                return None
            if fname in ("resolve", "absolute", "expanduser") and not node.args:
                return base
            if fname in ("with_name", "joinpath"):
                vals = [_path_value(a, rel, env) for a in node.args]
                if not vals or not all(v and v[0] == "str" for v in vals):
                    return None
                head = list(base[1][:-1]) if fname == "with_name" else list(base[1])
                parts = _norm(head + [x for v in vals for x in v[1].split("/")])
                return ("path", parts) if parts is not None else None
        return None
    if isinstance(node, ast.Attribute) and node.attr == "parent":
        base = _path_value(node.value, rel, env)
        return ("path", base[1][:-1]) if base and base[0] == "path" and base[1] else None
    if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Attribute) and node.value.attr == "parents" \
            and isinstance(node.slice, ast.Constant) and isinstance(node.slice.value, int):
        base = _path_value(node.value.value, rel, env)
        n = node.slice.value
        if base and base[0] == "path" and 0 <= n < len(base[1]):
            return ("path", base[1][:len(base[1]) - 1 - n])
        return None
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        left, right = _path_value(node.left, rel, env), _path_value(node.right, rel, env)
        if left and left[0] == "path" and right and right[0] == "str":
            parts = _norm(list(left[1]) + right[1].split("/"))
            return ("path", parts) if parts is not None else None
    return None


def _module_statements(body):
    """Module-level statements in order, including those inside module-level if / try blocks."""
    for st in body:
        yield st
        if isinstance(st, ast.If):
            yield from _module_statements(st.body + st.orelse)
        elif isinstance(st, ast.Try):
            yield from _module_statements(st.body + st.orelse + st.finalbody)


def _sys_path_dir(node: ast.AST, rel: Path, env: dict):
    """The plugin folder (parts) that a sys.path.insert(i, x) / sys.path.append(x) call adds, or None."""
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ("insert", "append") \
            and isinstance(node.func.value, ast.Attribute) and node.func.value.attr == "path" \
            and isinstance(node.func.value.value, ast.Name) and node.func.value.value.id == "sys" and node.args:
        v = _path_value(node.args[-1], rel, env)
        if v and v[0] == "path":
            return v[1]
    return None


def bare_module_file(root: Path, dirs, mod: str) -> str | None:
    """The plugin file a bare (not plugin-dotted) import resolves to through the given sys.path folders, if any."""
    top = mod.split(".")[0]
    if top in INTERNAL or top in sys.stdlib_module_names or top in MANDATORY:
        return None
    for d in dirs:
        base = Path(*d, *mod.split(".")) if d else Path(*mod.split("."))
        for cand in (base.with_suffix(".py"), base / "__init__.py"):
            if (root / cand).is_file():
                return cand.as_posix()
    return None


class Module:
    """Module-level path names (env) and the sys.path folders of one plugin file; names imported from another plugin
    module (from g4common import PLUGIN) take that module's value. A file's own folder counts as on sys.path (a
    script run directly)."""
    _cache: dict = {}

    def __init__(self, root: Path, rel: Path, tree: ast.AST | None = None, depth: int = 0):
        self.env: dict = {}
        self.dirs: list = [tuple(rel.parent.parts)]
        if tree is None:
            try:
                tree = ast.parse((root / rel).read_text(encoding="utf-8"))
            except (SyntaxError, OSError, UnicodeDecodeError):
                return
        body = tree.body if isinstance(tree, ast.Module) else []
        for st in _module_statements(body):
            if isinstance(st, (ast.Assign, ast.AnnAssign)) and st.value is not None:
                targets = st.targets if isinstance(st, ast.Assign) else [st.target]
                if len(targets) == 1 and isinstance(targets[0], ast.Name):
                    v = _path_value(st.value, rel, self.env)
                    if v:
                        self.env[targets[0].id] = v
            elif isinstance(st, ast.Expr):
                d = _sys_path_dir(st.value, rel, self.env)
                if d is not None and d not in self.dirs:
                    self.dirs.append(d)
            elif isinstance(st, ast.ImportFrom) and st.level == 0 and st.module and depth < 3:
                f = module_file(root, st.module) or bare_module_file(root, self.dirs, st.module)
                if f and f != rel.as_posix():
                    other = Module.get(root, Path(f), depth + 1)
                    for a in st.names:
                        if a.name in other.env:
                            self.env[a.asname or a.name] = other.env[a.name]
        for node in nodes_of(tree):  # sys.path changes inside functions still add folders for bare imports
            d = _sys_path_dir(node, rel, self.env)
            if d is not None and d not in self.dirs:
                self.dirs.append(d)

    @classmethod
    def get(cls, root: Path, rel: Path, depth: int = 0) -> Module:
        key = (str(root), rel.as_posix())
        if key not in cls._cache:
            cls._cache[key] = Module(root, rel, depth=depth)
        return cls._cache[key]


def bare_imports(tree: ast.AST, root: Path, mod_info: Module):
    """(line, plugin-relative file) of imports that resolve only through sys.path folders (import sibling)."""
    for node in nodes_of(tree):
        names = []
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names = [node.module]
        for n in names:
            f = bare_module_file(root, mod_info.dirs, n)
            if f:
                yield node.lineno, f


def path_loads(tree: ast.AST, rel: Path, root: Path, mod_info: Module | None = None):
    """(line, plugin-relative target) for every existing .py file of the plugin that the code names by path."""
    env = (mod_info or Module(root, rel, tree)).env
    seen = set()
    for node in nodes_of(tree):
        found = []
        if isinstance(node, (ast.BinOp, ast.Call)):
            v = _path_value(node, rel, env)
            if v and v[0] == "path" and v[1] and v[1][-1].endswith(".py"):
                found.append("/".join(v[1]))
        if isinstance(node, ast.Call):  # a plugin-relative string handed straight to a loader or a subprocess
            f = node.func
            if (f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else "") in LOADERS:
                for a in node.args:
                    for x in (a.elts if isinstance(a, (ast.List, ast.Tuple)) else [a]):
                        v = _path_value(x, rel, env)
                        if v and v[0] == "str" and PATH_CONSTANT.fullmatch(v[1].strip()):
                            found.append(v[1].strip())
        for target in found:
            if (root / target).is_file() and (node.lineno, target) not in seen:
                seen.add((node.lineno, target))
                yield node.lineno, target


def module_file(root: Path, mod: str) -> str | None:
    """The plugin-relative file of a dotted module (module.py or package/__init__.py), if it exists."""
    base = Path(*mod.split("."))
    for cand in (base.with_suffix(".py"), base / "__init__.py"):
        if (root / cand).is_file():
            return cand.as_posix()
    return None


def import_targets(tree: ast.AST, rel: Path, root: Path):
    """(line, plugin-relative file) of every plugin module an import names; 'from pkg import mod' names the
    submodule file (not the package's __init__.py) when mod is a module of pkg."""
    subs: dict = {}
    for node in nodes_of(tree):
        if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            found = [f for f in (module_file(root, f"{node.module}.{a.name}") for a in node.names) if f]
            if found:
                subs[(node.lineno, node.module)] = found
    for line, mod in imported_modules(tree, rel):
        for f in subs.get((line, mod)) or [module_file(root, mod)]:
            if f:
                yield line, f


def layer_of(layers: list, rel: str) -> tuple[int, int] | None:
    best = None
    for e in layers:
        p = e["path"]
        if (rel == p or (p.endswith("/") and rel.startswith(p))) and (best is None or len(p) > len(best[0])):
            best = (p, e["bounds"])
    return best[1] if best else None


def blank_examples(text: str, pattern: re.Pattern) -> str:
    """Replace example blocks by blank lines so line numbers stay correct."""
    return pattern.sub(lambda m: "\n" * m.group(0).count("\n"), text)


def required_fields(schema, out: set):
    if isinstance(schema, dict):
        out.update(schema.get("required", []))
        for v in schema.values():
            required_fields(v, out)
    elif isinstance(schema, list):
        for v in schema:
            required_fields(v, out)
    return out


def load_declarations(root: Path, declarations: dict | None, problems: list[str]) -> tuple[list, list]:
    """(layers with parsed bounds, valid handoff entries) of tools/layering_handoffs.json (or the given dict);
    every malformed part is appended to problems."""
    if declarations is None:
        f = root / HANDOFFS
        if not f.is_file():
            return [], []
        try:
            declarations = json.loads(f.read_text(encoding="utf-8"))
        except ValueError as exc:
            problems.append(f"{HANDOFFS} is not valid JSON: {exc}")
            return [], []
    if not isinstance(declarations, dict):
        problems.append(f"{HANDOFFS} must hold an object with 'layers' and 'handoffs'")
        return [], []
    layers = []
    for e in declarations.get("layers", []):
        m = LAYER.fullmatch(str(e.get("layer", ""))) if isinstance(e, dict) else None
        if not m or not isinstance(e.get("path"), str) or not str(e.get("source", "")).strip():
            problems.append(f"layer entry {e!r} needs path, layer (L0-L5 or a range such as L0-L3) and source")
            continue
        lo = int(m.group(1))
        layers.append({**e, "bounds": (lo, int(m.group(2) or lo))})
    entries, keys = [], set()
    for e in declarations.get("handoffs", []):
        if not isinstance(e, dict) or not all(isinstance(e.get(k), str) and e[k].strip()
                                              for k in ("loader", "loaded", "rule", "justification")):
            problems.append(f"handoff entry {e!r} needs loader, loaded, rule and a justification")
            continue
        if e["rule"] not in HANDOFF_RULES:
            problems.append(f"handoff entry {e['loader']} -> {e['loaded']}: rule {e['rule']!r} is not one of "
                            f"{', '.join(HANDOFF_RULES)}")
            continue
        key = (e["loader"], e["loaded"], e["rule"])
        if key in keys:
            problems.append(f"handoff entry {e['loader']} -> {e['loaded']} ({e['rule']}) is declared twice")
            continue
        keys.add(key)
        entries.append(e)
    return layers, entries


def target_allowed(comp: str, sub: str | None, target: str, deps: set) -> bool:
    """Whether a file of component (comp, sub) may load target under the import direction rules."""
    tcomp, tsub = component(Path(target))
    if (tcomp, tsub) == (comp, sub) or tcomp == "core":
        return True
    if tcomp == "contracts":
        return comp != "core"
    return comp == "profiles" and tcomp == "profiles" and tsub in deps


def check(root: Path, declarations: dict | None = None) -> list[dict]:
    """Violations of the plugin at root; declarations replaces tools/layering_handoffs.json when given."""
    root = root.resolve()
    Module._cache.clear()
    v: list[dict] = []
    stdlib = set(sys.stdlib_module_names)
    wl_path = root / "tools" / "layering_whitelist.json"
    whitelist = json.loads(wl_path.read_text()) if wl_path.is_file() else []

    def add(path: Path, line: int, rule: str, msg: str, text: str = "") -> None:
        rel = str(path.relative_to(root))
        for w in whitelist:
            if w["file"] == rel and re.search(w["pattern"], text or msg):
                return
        v.append({"file": rel, "line": line, "rule": rule, "message": msg})

    profiles = {}
    reg = root / "profiles" / "registry.json"
    if reg.is_file():
        for e in json.loads(reg.read_text()).get("profiles", []):
            pj = (reg.parent / e["path"] / "profile.json")
            if pj.is_file():
                p = json.loads(pj.read_text())
                profiles["/".join(Path(e["path"]).parts[:2])] = p
    namespaces = {p.get("evidence_namespace") for p in profiles.values()} - {None}
    for p in profiles.values():
        namespaces.update(p.get("vocabulary_namespaces", []))
    id_to_dir = {p["id"]: d for d, p in profiles.items()}
    problems: list[str] = []
    layers, entries = load_declarations(root, declarations, problems)
    declared = {(e["loader"], e["loaded"], e["rule"]): e for e in entries}
    used: set = set()

    def load_violation(path: Path, line: int, target: str, rule: str, msg: str) -> None:
        key = (str(path.relative_to(root)), target, rule)
        if key in declared:
            used.add(key)
            return
        v.append({"file": key[0], "line": line, "rule": rule, "loaded": target,
                  "message": f"{msg} (declare it in {HANDOFFS} with a justification, or remove the load)"})

    # Import scan
    for py in sorted(root.rglob("*.py")):
        rel = py.relative_to(root)
        comp, sub = component(rel)
        if comp in ("tools", "tests", "examples"):
            continue  # a fixtures/ folder elsewhere is scanned like any other code (T03)
        try:
            tree = ast.parse(py.read_text(encoding="utf-8"))
        except SyntaxError as exc:
            add(py, exc.lineno or 0, "parse", f"cannot parse: {exc.msg}")
            continue
        own = (comp, *(sub.split("/") if sub else ()))  # a relative import inside the own component is internal
        for line, mod in imported_modules(tree, rel):
            if comp in ("skills", "profiles", "adapters") and tuple(mod.split(".")[:len(own)]) == own:
                continue
            top = mod.split(".")[0]
            if comp in ("core", "contracts"):
                allowed = {"core"} | ({"contracts"} if comp == "contracts" else set())
                if top in INTERNAL and top not in allowed:
                    add(py, line, "direction", f"{comp}/ must not import '{mod}'")
                elif top not in INTERNAL and top not in stdlib and top not in MANDATORY:
                    add(py, line, "dependency", f"{comp}/ may use only stdlib and the mandatory environment; imports '{mod}'")
            elif comp == "skills":
                if top in INTERNAL - {"core", "contracts"}:
                    add(py, line, "direction", f"skills/{sub} may import only core and contracts; imports '{mod}'")
            elif comp == "adapters":
                if top in INTERNAL - {"core", "contracts"}:
                    add(py, line, "direction", f"adapters/{sub} may import only core and contracts; imports '{mod}'")
            elif comp == "profiles":
                if top in {"skills", "adapters", "tools", "tests", "examples"}:
                    add(py, line, "direction", f"profiles/{sub} may import only core, contracts and declared profiles; imports '{mod}'")
        # Loads by file path and layer directions (FUP4-LAYER)
        here = rel.as_posix()
        deps = {id_to_dir.get(d) for d in profiles.get(sub or "", {}).get("depends_on", [])} if comp == "profiles" else set()
        # test code (any tests/ folder) may load anything, as tests/ may import anything; docs/ has no import rule
        test_code = "tests" in rel.parts
        by_path, bare = [], []
        if not test_code and comp in COMPONENT_RULES:
            info = Module(root, rel, tree)
            by_path = sorted(set(path_loads(tree, rel, root, info)))
            bare = sorted(set(bare_imports(tree, root, info)) - set(by_path))
        for line, target in by_path:
            if not target_allowed(comp, sub, target, deps):
                load_violation(py, line, target, "path-load",
                               f"{comp}/{sub + '/' if sub else ''} loads {target} by file path")
        for line, target in bare:
            if not target_allowed(comp, sub, target, deps):
                load_violation(py, line, target, "path-load",
                               f"{comp}/{sub + '/' if sub else ''} imports {target} through a sys.path folder")
        mine = layer_of(layers, here)
        if mine:
            for line, target in sorted(set(by_path) | set(bare) | set(import_targets(tree, rel, root))):
                theirs = layer_of(layers, target)
                if target == here or not theirs:
                    continue
                if comp == "adapters" and component(Path(target)) == (comp, sub) and theirs[0] <= mine[1]:
                    continue  # one adapter is one tool (Appendix A maps adapters/cr-propagation as one L5 item)
                if theirs[0] > mine[1]:
                    load_violation(py, line, target, "upward-layer",
                                   f"{here} (L{mine[1]}) loads {target} of a higher layer (L{theirs[0]})")
                elif mine == (5, 5) and theirs == (5, 5):
                    load_violation(py, line, target, "domain-reuse",
                                   f"{here} (L5) loads the L5 file {target}; domain packages depend only on L0-L4 "
                                   "and the cross-cutting layer")

    for msg in problems:
        v.append({"file": HANDOFFS, "line": 0, "rule": "handoff-entry", "message": msg})
    for key in declared:
        if key not in used:
            gone = [f for f in key[:2] if not (root / f).is_file()]
            v.append({"file": HANDOFFS, "line": 0, "rule": "stale-handoff", "loaded": key[1],
                      "message": f"declared {key[2]} {key[0]} -> {key[1]} matches no load"
                                 + (f" ({', '.join(gone)} missing)" if gone else "") + ": remove or correct the entry"})

    # Text scan
    for f in sorted(root.rglob("*")):
        if not f.is_file() or f.suffix not in (".py", ".md", ".json"):
            continue
        rel = f.relative_to(root)
        comp, sub = component(rel)
        text = f.read_text(encoding="utf-8", errors="replace")
        if comp == "profiles" and sub:
            own = profiles.get(sub, {})
            deps = {id_to_dir.get(d) for d in own.get("depends_on", [])}
            for m in re.finditer(r"profiles/((?:experiments|theory)/[a-z0-9-]+)", text):
                if m.group(1) != sub and m.group(1) not in deps:
                    add(f, text.count("\n", 0, m.start()) + 1, "direction",
                        f"profiles/{sub} references profiles/{m.group(1)} without declaring it in depends_on", m.group(0))
            continue
        if comp == "core" and f.suffix == ".py":
            for m in re.finditer(r"""["'][^"'\n]*\b(profiles|adapters|skills)/""", text):
                add(f, text.count("\n", 0, m.start()) + 1, "direction", f"core/ references a {m.group(1)}/ path", m.group(0))
        scanned = comp in ("core", "contracts") or (comp == "skills")
        if not scanned or "fixtures" in rel.parts or rel.parts[:2] == ("contracts", "vocab"):
            continue
        body = blank_examples(text, MD_EXAMPLE if f.suffix == ".md" else PY_EXAMPLE)
        patterns = [(EXPERIMENT_NAMES, "experiment-name"), (PROFILE_ID, "profile-id"),
                    (r"profiles/(?:experiments|theory)/[a-z0-9-]+", "profile-path")]
        if namespaces:
            patterns.append((r"\b(" + "|".join(sorted(map(re.escape, namespaces))) + r"):[A-Za-z0-9_]", "namespace"))
        for pat, rule in patterns:
            for m in re.finditer(pat, body):
                line = body.count("\n", 0, m.start()) + 1
                add(f, line, f"hard-coded-{rule}", f"'{m.group(0)}' outside an example block", m.group(0))

    # Schema scan: no collider-only or AMS-only required field
    for s in sorted((root / "contracts" / "schemas").glob("*.json")) if (root / "contracts" / "schemas").is_dir() else []:
        req = required_fields(json.loads(s.read_text()), set())
        for bad in sorted(req & COLLIDER_OR_AMS_FIELDS):
            add(s, 0, "schema-term", f"core schema requires experiment-specific field '{bad}'")

    # Stewards
    owners_file = root / "core" / "OWNERS.json"
    owners = json.loads(owners_file.read_text()).get("modules", {}) if owners_file.is_file() else {}
    if (root / "core").is_dir():
        for item in sorted((root / "core").iterdir()):
            name = item.stem if item.suffix in (".py", ".json") else item.name
            if name in ("__init__", "__pycache__", "OWNERS") or item.name.startswith("."):
                continue
            if name not in owners:
                add(item, 0, "steward", f"core module '{name}' has no steward in core/OWNERS.json")
            elif (owners[name] or {}).get("steward") not in SKILLS:
                add(item, 0, "steward", f"core module '{name}' has steward {(owners[name] or {}).get('steward')!r} in "
                    f"core/OWNERS.json, which is not a skill name ({', '.join(SKILLS)})")
    return v


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    root = Path(args[args.index("--root") + 1]) if "--root" in args else Path(__file__).resolve().parents[1]
    violations = check(root)
    print(json.dumps({"ok": not violations, "violations": violations}, indent=1))
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main())

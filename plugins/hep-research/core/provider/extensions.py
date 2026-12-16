"""Controlled extension-point registry extension-registry/1 (hep-statistics R8; steward hep-computing). Standard library
only.

The same pattern as the propagation-provider registry cr-provider/1 (registry.py): nothing is searched for, and only a
component that is registered by the code (a built-in) or listed in a declaration file the caller names explicitly (a
user component) can run. This module is generic: it knows extension points only as ExtensionPoint objects that the
owning layer defines (for statistics: core/stats/extension_points.py), and it never imports that layer.

Rules:
- A component is (point, id, version, implementation, applicability, declares). Built-in components are registered
  with ExtensionRegistry.register(); user components come from a declaration file:
    {"format": "extension-registry/1",
     "components": [{"point": "<point name>", "id": "<lower-case id>", "version": "<text>",
                     "entrypoint": "<file.py>:<function>", "applicability": {"conditions": [...], "shared": {...}},
                     "declares": {<point-specific keys>}, "description": "<optional text>"}]}
  The entrypoint path is relative to the declaration file's folder (an absolute path is refused), must not contain
  '..', must not go through a link in any folder below the declaration folder, and must name a regular file (not a
  link). It runs only with allow_plugin (the --allow-plugin option of the tool), because it runs the user's Python with the
  user's permissions. A user id must not shadow a built-in id or another user id of the same point.
- Every component declares its own applicability conditions (the condition format of tool contract 1.2.0, block
  "applicability"; the owning layer checks the conditions and evaluates them at run time).
- A user component is user_supplied. Its results carry the artifact label component-unclosed until closure evidence
  (an assumption-ledger item component-closure that passed with an evidence_ref) is attached to the result:
  closure_record() and unclosed_labels() decide this from the ledger items of the run.
- load_callable() and exec_user_module() are the one way plugin code is loaded; the existing --allow-plugin options of
  the hep-statistics tools use them, so their behaviour (messages, caching, exit codes) is unchanged.

API summary (all names below are public):
  ExtensionPoint(name, summary, requirement, declares_required=(), declares_optional=(), interface="")
  Component(point, component_id, version, implementation, applicability, declares, origin, source, sha256, description)
  ExtensionRegistry(points, validator=None).register(component) / .add_user_document(doc, base_dir=, allow_plugin=, origin_ref=)
      / .load_user_file(path, allow_plugin=) / .get(point, id) / .components(point=None) / .describe()
  load_callable(ref, base_dir, allow=, ...) -> (callable, Path);  exec_user_module(path, module_name) -> module
  closure_record(component, ledger) -> dict;  unclosed_labels(records) -> list;
  legacy_plugin_record(point, path, function) -> dict (the existing --allow-plugin options)
Errors: ExtensionError (an unusable declaration or a refused selection: exit 2 in a CLI), UserCodeError (the user's
code failed to load or raised: status failed, exit 1).
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import stat
import sys
from dataclasses import dataclass, field
from pathlib import Path
from collections.abc import Callable, Iterable, Mapping
from typing import Any

REGISTRY_FORMAT = "extension-registry/1"
UNCLOSED_LABEL = "component-unclosed"
CLOSURE_EVIDENCE = "component-closure"
ORIGINS = ("builtin", "user")
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,45}$")  # fits the ledger source pattern with the point name
COMPONENT_KEYS = {"point", "id", "version", "entrypoint", "applicability", "declares", "description"}
REQUIRED_KEYS = {"point", "id", "version", "entrypoint", "applicability"}


class ExtensionError(ValueError):
    """An unusable declaration, an unknown point or component, or a component refused at admission (exit 2)."""


class UserCodeError(RuntimeError):
    """The user's code failed to load or raised; .original holds the exception (status failed, exit 1)."""

    def __init__(self, message: str, original: BaseException | None = None) -> None:
        super().__init__(message)
        self.original = original


@dataclass(frozen=True)
class ExtensionPoint:
    """A named place where a component can be plugged in. requirement: the correctness requirement every component
    of the point meets (text for the documentation and the record); declares_required / declares_optional: the
    point-specific keys of a declaration's "declares" object; interface: the call signature of the implementation."""
    name: str
    summary: str
    requirement: str
    declares_required: tuple = ()
    declares_optional: tuple = ()
    interface: str = ""


@dataclass(frozen=True)
class Component:
    point: str
    component_id: str
    version: str
    implementation: Callable[..., Any]
    applicability: Mapping = field(default_factory=dict)
    declares: Mapping = field(default_factory=dict)
    origin: str = "builtin"
    source: str = ""          # module:function of a built-in, or the absolute path:function of a user component
    sha256: str | None = None  # SHA-256 of a user component's file
    description: str = ""

    @property
    def user_supplied(self) -> bool:
        return self.origin == "user"

    @property
    def key(self) -> str:
        return f"{self.point}/{self.component_id}"


# ------------------------------------------------------------------------------------------------ loading user code
def file_sha256(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 16), b""):
            h.update(block)
    return h.hexdigest()


def exec_user_module(path, module_name: str):
    """Import the user's file as a fresh module (no __pycache__ written); UserCodeError if it fails to load."""
    sys.dont_write_bytecode = True  # importing the user's file (and what it imports later) leaves no __pycache__
    spec = importlib.util.spec_from_file_location(module_name, str(path))
    if spec is None or spec.loader is None:
        raise UserCodeError(f"cannot import {path}")
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
    except Exception as exc:  # noqa: BLE001 - any failure of user code is reported, never a traceback
        raise UserCodeError(f"{type(exc).__name__}: {exc}", exc) from exc
    return mod


def resolve_user_path(path_text: str, base_dir, *, refuse_links: bool = True) -> Path:
    """The user file named by path_text, relative to base_dir (the declaration file's folder). With refuse_links (the
    default) the path must be relative, must not contain '..', and no component below base_dir may be a link; the
    file must be a regular file. ExtensionError otherwise, or if the file is missing."""
    if "\0" in str(path_text):
        raise ExtensionError("the entrypoint path contains a NUL character")
    rel = Path(str(path_text))
    if refuse_links:
        if rel.is_absolute():
            raise ExtensionError(f"the entrypoint {path_text} must be relative to the declaration file's folder")
        if ".." in rel.parts:
            raise ExtensionError(f"the entrypoint {path_text} must not contain '..'")
        if base_dir is None:
            raise ExtensionError(f"the entrypoint {path_text} needs the declaration file's folder (base_dir is None)")
    path = rel if rel.is_absolute() else (Path(base_dir) / rel if base_dir is not None else rel)
    if refuse_links:
        step = Path(base_dir)
        for part in rel.parts[:-1]:  # every folder between the declaration folder and the file
            step = step / part
            try:
                is_link = stat.S_ISLNK(os.lstat(step).st_mode)
            except OSError:
                is_link = False  # a missing folder: the file test below reports it
            if is_link:
                raise ExtensionError(f"the entrypoint {path_text} goes through the link {step} (links refused)")
    try:
        mode = os.lstat(path).st_mode if refuse_links else os.stat(path).st_mode
    except OSError:
        mode = None
    if mode is None or not stat.S_ISREG(mode):
        raise ExtensionError(f"the entrypoint file {path} is not a regular file" + (" (links refused)" if refuse_links
                                                                                    else ""))
    return path


def load_callable(ref: str, base_dir=None, *, allow: bool, module_name: str = "extension_component",
                  refuse_links: bool = True) -> tuple[Callable, Path]:
    """The function named by "path:function". It runs user code, so only with allow (--allow-plugin): otherwise
    ExtensionError. A missing file, a bad reference or a missing function is ExtensionError; a failure while importing
    the file is UserCodeError."""
    path_text, sep, fn_name = str(ref).rpartition(":")
    if not sep or not path_text or not fn_name:
        raise ExtensionError(f"an entrypoint is 'path:function', got {ref!r}")
    if not allow:
        raise ExtensionError("a user component runs your Python file with your permissions; pass --allow-plugin "
                             "(allow_plugin=True) to run it")
    path = resolve_user_path(path_text, base_dir, refuse_links=refuse_links)
    mod = exec_user_module(path, module_name)
    fn = getattr(mod, fn_name, None)
    if not callable(fn):
        raise ExtensionError(f"the entrypoint file {path} has no function {fn_name!r}")
    return fn, path


# ------------------------------------------------------------------------------------------------------- registry
class ExtensionRegistry:
    """The components available to one run, by point. Built-ins are registered by the owning layer; user components
    only from a declaration the caller names (add_user_document, load_user_file)."""

    def __init__(self, points: Iterable[ExtensionPoint],
                 validator: Callable[[Component], None] | None = None) -> None:
        """validator(component) raises ExtensionError for a component the owning layer refuses (for example a
        malformed applicability block); it runs before a component is registered, built-in or user."""
        self.validator = validator
        self.points: dict[str, ExtensionPoint] = {}
        for p in points:
            if p.name in self.points:
                raise ExtensionError(f"extension point {p.name!r} is defined twice")
            self.points[p.name] = p
        self._components: dict[str, dict[str, Component]] = {name: {} for name in self.points}

    def _point(self, name: str) -> ExtensionPoint:
        if name not in self.points:
            raise ExtensionError(f"unknown extension point {name!r}; one of {', '.join(self.points)}")
        return self.points[name]

    def register(self, component: Component) -> Component:
        """Add a component (a built-in, or a user component already loaded); ExtensionError on a duplicate id."""
        point = self._point(component.point)
        if component.origin not in ORIGINS:
            raise ExtensionError(f"origin must be one of {ORIGINS}")
        if not ID_RE.match(component.component_id):
            raise ExtensionError(f"component id {component.component_id!r}: lower-case letters, digits and '-' (at most 46)")
        problems = check_declares(point, component.declares)
        if problems:
            raise ExtensionError(f"{component.key}: " + "; ".join(problems))
        if not isinstance(component.applicability, Mapping) or not isinstance(
                component.applicability.get("conditions"), list):
            raise ExtensionError(f"{component.key}: every component declares its applicability conditions "
                                 "({'conditions': [...]}, possibly empty)")
        if self.validator is not None:
            self.validator(component)
        have = self._components[point.name]
        if component.component_id in have:
            raise ExtensionError(f"{component.key} is registered twice (a user component never replaces a built-in)")
        have[component.component_id] = component
        return component

    def add_user_document(self, doc, *, base_dir, allow_plugin: bool, origin_ref: str = "<document>") -> list:
        """Load the user components of an extension-registry/1 document. Every problem is collected and reported in
        one ExtensionError; nothing is registered unless the whole document is usable."""
        if not isinstance(doc, dict) or doc.get("format") != REGISTRY_FORMAT or not isinstance(doc.get("components"),
                                                                                               list):
            raise ExtensionError(f"an extension declaration is {{'format': '{REGISTRY_FORMAT}', 'components': [...]}}")
        if set(doc) - {"format", "components", "description"}:
            raise ExtensionError("an extension declaration holds only format, components and description")
        problems: list[str] = []
        staged: list[tuple[dict, str]] = []
        seen: set = set()
        for k, item in enumerate(doc["components"]):
            where = f"{origin_ref} components[{k}]"
            if not isinstance(item, dict):
                problems.append(f"{where}: an object")
                continue
            missing, unknown = sorted(REQUIRED_KEYS - set(item)), sorted(set(item) - COMPONENT_KEYS)
            if missing or unknown:
                problems.append(f"{where}: missing {missing}, unknown {unknown}")
                continue
            if item["point"] not in self.points:
                problems.append(f"{where}: unknown extension point {item['point']!r}")
                continue
            if not isinstance(item["id"], str) or not ID_RE.match(item["id"]):
                problems.append(f"{where}: id is lower-case letters, digits and '-' (at most 46)")
                continue
            if not isinstance(item["version"], str) or not item["version"]:
                problems.append(f"{where}: version is a non-empty string")
            if not isinstance(item.get("declares", {}), dict):
                problems.append(f"{where}: declares is an object")
            else:
                problems += [f"{where}: {p}" for p in check_declares(self.points[item["point"]], item.get("declares",
                                                                                                          {}))]
            appl = item["applicability"]
            if not isinstance(appl, dict) or not isinstance(appl.get("conditions"), list):
                problems.append(f"{where}: applicability is {{'conditions': [...]}} (every component declares its own)")
            key = (item["point"], item["id"])
            if key in seen or item["id"] in self._components[item["point"]]:
                problems.append(f"{where}: {item['point']}/{item['id']} already exists (a user component never "
                                "replaces a built-in or another component)")
            seen.add(key)
            staged.append((item, where))
        if problems:
            raise ExtensionError("; ".join(problems))
        loaded: list[Component] = []
        for item, where in staged:
            try:
                fn, path = load_callable(item["entrypoint"], base_dir, allow=allow_plugin,
                                         module_name=f"extension_{item['point'].replace('-', '_')}_"
                                                     f"{re.sub(r'[^a-z0-9]', '_', item['id'])}")
            except ExtensionError as exc:
                raise ExtensionError(f"{where}: {exc}") from None
            except UserCodeError as exc:
                raise UserCodeError(f"{where}: the entrypoint failed to load: {exc}", exc.original) from exc
            loaded.append(Component(item["point"], item["id"], item["version"], fn, dict(item["applicability"]),
                                    dict(item.get("declares", {})), "user",
                                    f"{path.resolve()}:{item['entrypoint'].rpartition(':')[2]}", file_sha256(path),
                                    str(item.get("description", ""))))
        for c in loaded:  # validate all before registering any: a document is loaded whole or not at all
            if self.validator is not None:
                self.validator(c)
        for c in loaded:
            self.register(c)
        return loaded

    def load_user_file(self, path, *, allow_plugin: bool) -> list:
        path = Path(path)
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ExtensionError(f"cannot read the extension declaration {path}: {exc}") from None
        return self.add_user_document(doc, base_dir=path.resolve().parent, allow_plugin=allow_plugin,
                                      origin_ref=path.name)

    def get(self, point: str, component_id: str) -> Component:
        have = self._components[self._point(point).name]
        if component_id not in have:
            raise ExtensionError(f"no component {component_id!r} at extension point {point!r}; available: "
                                 f"{', '.join(sorted(have)) or 'none'}")
        return have[component_id]

    def components(self, point: str | None = None) -> list:
        if point is not None:
            return list(self._components[self._point(point).name].values())
        return [c for name in self.points for c in self._components[name].values()]

    def describe(self) -> dict:
        """A JSON-ready listing of the points and their components (no callables)."""
        return {"format": REGISTRY_FORMAT,
                "points": [{"name": p.name, "summary": p.summary, "requirement": p.requirement,
                            "interface": p.interface, "declares_required": list(p.declares_required),
                            "declares_optional": list(p.declares_optional),
                            "components": [component_summary(c) for c in self._components[p.name].values()]}
                           for p in self.points.values()]}


def check_declares(point: ExtensionPoint, declares) -> list:
    if not isinstance(declares, Mapping):
        return ["declares is an object"]
    allowed = set(point.declares_required) | set(point.declares_optional)
    missing = [k for k in point.declares_required if k not in declares]
    unknown = sorted(set(declares) - allowed)
    out = []
    if missing:
        out.append(f"declares misses {missing} (point {point.name})")
    if unknown:
        out.append(f"declares has unknown keys {unknown} (point {point.name} takes {sorted(allowed)})")
    return out


def component_summary(c: Component) -> dict:
    out = {"point": c.point, "id": c.component_id, "version": c.version, "origin": c.origin, "source": c.source,
           "declares": dict(c.declares), "conditions": [x.get("id") for x in c.applicability.get("conditions", [])
                                                         if isinstance(x, Mapping)]}
    if c.sha256:
        out["sha256"] = c.sha256
    if c.description:
        out["description"] = c.description
    return out


# -------------------------------------------------------------------------------------------------------- closure
def closure_attached(ledger: Iterable[Mapping]) -> bool:
    """Whether the run's ledger holds closure evidence: an item component-closure with result pass, action none and an
    evidence_ref (ref and sha256); the publication gate resolves and checks the reference."""
    for item in ledger or ():
        ref = item.get("evidence_ref") if isinstance(item, Mapping) else None
        if (item.get("name") == CLOSURE_EVIDENCE and item.get("result") == "pass" and item.get("action") == "none"
                and isinstance(ref, Mapping) and ref.get("ref") and ref.get("sha256")):
            return True
    return False


def closure_record(component: Component, ledger: Iterable[Mapping] = ()) -> dict:
    """The output record of one component used in a run: closure 'builtin' (validated with the plugin),
    'attached' (a user component with closure evidence in the ledger) or 'missing' (label component-unclosed)."""
    rec = {"point": component.point, "id": component.component_id, "version": component.version,
           "origin": component.origin, "source": component.source}
    if component.sha256:
        rec["sha256"] = component.sha256
    rec["closure"] = "builtin" if not component.user_supplied else (
        "attached" if closure_attached(ledger) else "missing")
    return rec


def legacy_plugin_record(point: str, path, function: str) -> dict:
    """The extension_components record of a model loaded by an existing --allow-plugin option (covariance_fit.py,
    tail_extrapolation.py). These keep their behaviour in phase 2 (spec R8): the record names the user component and
    its file hash, closure 'not-assessed', and no label is added (the label decision for them is recorded in the
    hep-statistics reference extension-points.md)."""
    rec = {"point": point, "id": "allow-plugin", "version": "unversioned", "origin": "user",
           "source": f"{path}:{function}", "closure": "not-assessed"}
    try:
        rec["sha256"] = file_sha256(path)
    except OSError:
        pass
    return rec


def unclosed_labels(records: Iterable[Mapping]) -> list:
    """['component-unclosed'] when any record has closure 'missing', else []."""
    return [UNCLOSED_LABEL] if any(r.get("closure") == "missing" for r in records) else []

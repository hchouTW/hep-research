"""One front end to the format readers of the plugin (R9), and the registry of every reader with its owner.

The plugin already reads published and ROOT formats in several places; this module does not add a second reader of
any of them. It calls the hep-statistics readers in this process, reads the shared interchange contract the other
skills' readers write (the `dataset-record` artifact, which hepdata_record.py and import_published_table.py produce
from HEPData, CSV and FITS tables), and lists every reader in READERS with its owner, entry, output, and what it does
with units and asymmetric errors (tests check each listed file and function exists).

- read_dataset_record(path): a dataset-record (contracts `dataset-record`, `extension.data`) as a plain table: edges,
  values, unit, observable, covariance block, status labels, and every uncertainty component as written. Asymmetric
  errors stay asymmetric: a "<name> (+)" and "<name> (-)" pair of components (both producers and hepdata_export.py
  mark them `"gaussian": false`; a pair is listed whatever its flag, the rule of build_covariance.py's refusal) is
  listed in `asymmetric`, never merged or averaged. A
  non-Gaussian component named as one side ("(+)" or "(-)" in its name) without its other side is listed in
  `one_sided`: its numbers are kept as stored, and it is never treated as a symmetric error (adapters/geant4/assets/
  geant4_run.py's tables wrote one, "statistical (+) replica spread ...", until FIX-GEANT4-ASYM; they write the pair).
- require_symmetric(table): raise AsymmetricErrors naming the pairs and one-sided components, for a caller that needs
  symmetric errors (so it refuses instead of symmetrizing).
- dataset_payload(table): the `extension.data` object back, equal to the one read (the round trip).
- read_matrix(path, record, source_url, citation): a published whitespace-separated n x n matrix with labels from the
  record's bin edges: build_covariance.py import-matrix, the same function, in this process (needs NumPy).
- read_root_object(path, name, kind): TGraphAsymmErrors or TMatrixDSym (root_objects; uproot or PyROOT).
Readers that exist only as a CLI (RooFitResult: roofit_fit_check.py result) are api entry points (api.ENTRY_POINTS).
Errors: ReaderError (bad or unreadable input; the CLI class "rejected", exit 2); root_objects.MissingBackend (exit 3).
"""
from __future__ import annotations

import argparse
import copy
import importlib.util
import json
import math
import re
from pathlib import Path

from .root_objects import MissingBackend, ReaderError, read_graph_asymm_errors, read_matrix_sym

PLUGIN = Path(__file__).resolve().parents[4]
_SCRIPTS = Path(__file__).resolve().parents[1]
ASYMMETRIC_SIDE = re.compile(r"(.*) \(([+-])\)")   # hepdata_record.py, import_published_table.py, hepdata_export.py
ONE_SIDE = re.compile(r"\([+-]\)")

# Every format reader of the plugin. owner: the skill (or adapter) that owns the file; entry: file and function, or
# the CLI; output: what it gives; api: the function of this package that reaches it (None: run the owner's CLI and
# read its output artifact with the named function).
READERS = (
    {"format": "dataset-record (JSON)", "owner": "hep-statistics",
     "entry": "skills/hep-statistics/scripts/hep_statistics/formats.py:read_dataset_record",
     "output": "table: edges, values, unit, components", "units": "kept (data.unit, observable variables)",
     "asymmetric": "kept: '(+)'/'(-)' pair, gaussian false, listed in 'asymmetric'", "needs": "standard library",
     "api": "read_dataset_record"},
    {"format": "HEPData table (JSON; YAML with PyYAML), its covariance or correlation table", "owner": "adapters/hepdata",
     "entry": "adapters/hepdata/assets/hepdata_record.py:build", "output": "dataset-record file",
     "units": "kept (header units)", "asymmetric": "kept: '(+)'/'(-)' pair, gaussian false",
     "needs": "standard library; PyYAML for YAML", "api": "read_dataset_record (on its output)"},
    {"format": "CSV, FITS or HEPData table with a spec", "owner": "hep-theory",
     "entry": "skills/hep-theory/scripts/import_published_table.py:build", "output": "dataset-record file",
     "units": "from the spec's observable", "asymmetric": "kept: '(+)'/'(-)' pair, gaussian false",
     "needs": "standard library; astropy for FITS, PyYAML for YAML", "api": "read_dataset_record (on its output)"},
    {"format": "dataset-record to a HEPData submission (writer)", "owner": "adapters/hepdata",
     "entry": "adapters/hepdata/assets/hepdata_export.py:build_tables", "output": "HEPData tables",
     "units": "kept", "asymmetric": "a '(+)'/'(-)' pair written as asymerror", "needs": "standard library",
     "api": None},
    {"format": "published text matrix (n x n, '#' comments)", "owner": "hep-statistics",
     "entry": "skills/hep-statistics/scripts/build_covariance.py:import_matrix", "output": "validator document",
     "units": "(record unit)^2", "asymmetric": "not applicable", "needs": "NumPy", "api": "read_matrix"},
    {"format": "dataset-record uncertainty columns to a covariance (dataset, series)", "owner": "hep-statistics",
     "entry": "skills/hep-statistics/scripts/build_covariance.py:build_dataset", "output": "covariance proposal",
     "units": "(record unit)^2",
     "asymmetric": "refused in C (exit 2): a '(+)'/'(-)' pair, or a lone non-Gaussian side, unless excluded",
     "needs": "NumPy", "api": None},
    {"format": "TH1 (ROOT file via PyROOT or uproot; or its canonical JSON form)", "owner": "hep-computing",
     "entry": "skills/hep-computing/scripts/check_histogram_errors.py:read_uproot",
     "output": "canonical histogram form (flow bins included)", "units": "axis titles as stored",
     "asymmetric": "not applicable (sumw2)", "needs": "PyROOT or uproot", "api": None},
    {"format": "TH1 statistics (reuses the canonical reader with uproot)", "owner": "hep-computing",
     "entry": "skills/hep-computing/scripts/summarize_histogram_statistics.py:parse_args", "output": "summary",
     "units": "as stored", "asymmetric": "not applicable", "needs": "PyROOT or uproot", "api": None},
    {"format": "TH1-TH3 comparison", "owner": "hep-computing",
     "entry": "skills/hep-computing/scripts/compare_root_histograms.py:_hist_from_uproot", "output": "comparison",
     "units": "as stored", "asymmetric": "not applicable", "needs": "PyROOT or uproot", "api": None},
    {"format": "TH1 for event displays", "owner": "hep-computing",
     "entry": "skills/hep-computing/assets/event-display/export_histogram.py:read_root_th1", "output": "display JSON",
     "units": "as stored", "asymmetric": "not applicable", "needs": "uproot", "api": None},
    {"format": "systematic-variation histograms (ROOT file)", "owner": "hep-measurement",
     "entry": "skills/hep-measurement/scripts/check_systematic_variations.py", "output": "variation checks",
     "units": "as stored", "asymmetric": "up and down variations kept separate", "needs": "PyROOT", "api": None},
    {"format": "RooFitResult", "owner": "hep-statistics",
     "entry": "skills/hep-statistics/scripts/roofit_fit_check.py:check_result", "output": "fit status and parameters",
     "units": "not stored by RooFit", "asymmetric": "kept (MINOS errors)", "needs": "PyROOT",
     "api": "roofit_result"},
    {"format": "TGraphAsymmErrors", "owner": "hep-statistics",
     "entry": "skills/hep-statistics/scripts/hep_statistics/root_objects.py:read_graph_asymm_errors",
     "output": "x, y, exl, exh, eyl, eyh", "units": "axis titles as stored (x_title, y_title from fHistogram)",
     "asymmetric": "kept (low and high)",
     "needs": "PyROOT or uproot", "api": "read_root_object"},
    {"format": "TMatrixDSym", "owner": "hep-statistics",
     "entry": "skills/hep-statistics/scripts/hep_statistics/root_objects.py:read_matrix_sym",
     "output": "n x n matrix (the packed upper triangle a file stores is expanded; other lengths refused)",
     "units": "not stored by ROOT",
     "asymmetric": "not applicable", "needs": "PyROOT or uproot", "api": "read_root_object"},
)


class AsymmetricErrors(ValueError):
    """The table holds asymmetric errors and the caller needs symmetric ones: refuse, never symmetrize."""


def _build_covariance():
    """The hep-statistics build_covariance.py module (its import-matrix reader), loaded once by path."""
    global _BC
    try:
        return _BC
    except NameError:
        pass
    spec = importlib.util.spec_from_file_location("hep_statistics._build_covariance", _SCRIPTS / "build_covariance.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    _BC = module
    return module


def _number_list(value, what: str) -> list[float]:
    if not isinstance(value, list) or not value:
        raise ReaderError(f"{what} must be a non-empty list of numbers")
    for v in value:
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            raise ReaderError(f"{what} must hold finite numbers")
    return list(value)


def asymmetric_pairs(components: list[dict]) -> tuple[list[dict], list[str]]:
    """([{"name", "plus", "minus"}] for every '(+)'/'(-)' pair, whatever its gaussian flag, [names of non-Gaussian
    components named as one side without the other]). The same rule as build_covariance.py's refusal (F3): two sides
    are never two sources; a lone side counts only when marked gaussian false. A side given twice is refused."""
    sides: dict[str, dict[str, dict]] = {}
    one_sided = []
    for c in components:
        name = str(c.get("name", ""))
        m = ASYMMETRIC_SIDE.fullmatch(name)
        if m:
            if m.group(2) in sides.setdefault(m.group(1), {}):
                raise ReaderError(f"asymmetric component {name!r} appears twice")
            sides[m.group(1)][m.group(2)] = c
        elif c.get("gaussian") is False and ONE_SIDE.search(name):
            one_sided.append(name)
    pairs = []
    for base, got in sides.items():
        if set(got) == {"+", "-"}:
            pairs.append({"name": base, "plus": got["+"]["name"], "minus": got["-"]["name"]})
        else:
            lone = next(iter(got.values()))
            if lone.get("gaussian") is False:
                one_sided.append(lone["name"])
    return pairs, one_sided


def read_dataset_record(path) -> dict:
    """A dataset-record file as a table (module docstring). The document is read, not changed."""
    path = Path(path)
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ReaderError(f"cannot read {path}: {exc}") from exc
    except ValueError as exc:
        raise ReaderError(f"{path} is not JSON: {exc}") from exc
    if not isinstance(doc, dict) or doc.get("artifact_type") != "dataset-record":
        raise ReaderError(f"{path}: not a dataset-record artifact")
    ext = doc.get("extension")
    payload = ext.get("data") if isinstance(ext, dict) else None
    if not isinstance(payload, dict):
        raise ReaderError(f"{path}: no binned payload (extension.data)")
    values = _number_list(payload.get("values"), "data.values")
    edges = _number_list(payload.get("edges"), "data.edges")
    if len(edges) != len(values) + 1 or any(b <= a for a, b in zip(edges, edges[1:])):
        raise ReaderError(f"data.edges must be {len(values) + 1} increasing numbers")
    components = payload.get("uncertainties") or []
    if not isinstance(components, list):
        raise ReaderError("data.uncertainties must be a list")
    for c in components:
        if not isinstance(c, dict) or not isinstance(c.get("name"), str) or not c["name"]:
            raise ReaderError("every uncertainty component needs a name")
        if "values" in c:
            vals = _number_list(c["values"], f"uncertainty {c['name']!r}")
            if len(vals) != len(values):
                raise ReaderError(f"uncertainty {c['name']!r} has {len(vals)} values for {len(values)} bins")
            if any(v < 0 for v in vals):
                raise ReaderError(f"uncertainty {c['name']!r}: values are magnitudes and must be >= 0")
        elif not c.get("covariance_ref"):
            raise ReaderError(f"uncertainty {c['name']!r} has neither per-bin values nor a covariance_ref")
    pairs, one_sided = asymmetric_pairs(components)
    return {"path": str(path), "artifact_id": doc.get("artifact_id"), "dataset_id": ext.get("dataset_id"),
            "status": list(doc.get("status") or []), "unit": payload.get("unit"), "edges": edges, "values": values,
            "observable": copy.deepcopy(ext.get("observable")), "covariance": copy.deepcopy(ext.get("covariance")),
            "components": copy.deepcopy(components), "asymmetric": pairs, "one_sided": one_sided,
            "extra": {k: copy.deepcopy(v) for k, v in payload.items()
                      if k not in ("edges", "values", "unit", "uncertainties")}}


def require_symmetric(table: dict) -> None:
    """Refuse a table with asymmetric errors (AsymmetricErrors names the pairs); never symmetrize them."""
    names = [p["name"] for p in table.get("asymmetric") or []] + list(table.get("one_sided") or [])
    if names:
        raise AsymmetricErrors(f"asymmetric or one-sided errors {names}: this use needs symmetric errors; give a "
                               "symmetric component explicitly (a stated rule), never an average of the two sides")


def dataset_payload(table: dict) -> dict:
    """The extension.data object of the table read by read_dataset_record (equal to the one in the file)."""
    out = {"edges": list(table["edges"]), "values": list(table["values"]), "unit": table["unit"],
           "uncertainties": copy.deepcopy(table["components"])}
    out.update(copy.deepcopy(table.get("extra") or {}))
    if out["unit"] is None:
        del out["unit"]
    return out


def read_matrix(path, record, source_url: str | None = None, citation: str | None = None) -> dict:
    """build_covariance.py import-matrix, in this process: the validator document of a published matrix file."""
    try:
        import numpy as np
    except ImportError as exc:
        raise MissingBackend("NumPy is needed to read a published matrix (build_covariance.py import-matrix)") from exc
    bc = _build_covariance()
    try:
        return bc.import_matrix(argparse.Namespace(matrix=str(path), record=str(record), source_url=source_url,
                                                   citation=citation), np)
    except (bc.InputError, ValueError) as exc:
        raise ReaderError(str(exc)) from exc


def read_root_object(path, name: str, kind: str, backend: str = "auto") -> dict:
    """kind 'TGraphAsymmErrors' or 'TMatrixDSym' (root_objects)."""
    readers = {"TGraphAsymmErrors": read_graph_asymm_errors, "TMatrixDSym": read_matrix_sym}
    if kind not in readers:
        raise ReaderError(f"kind must be one of {sorted(readers)}; TH1-TH3 are read by hep-computing's canonical "
                          "reader (READERS)")
    return readers[kind](path, name, backend=backend)


__all__ = ["READERS", "AsymmetricErrors", "MissingBackend", "ReaderError", "asymmetric_pairs", "dataset_payload",
           "read_dataset_record", "read_matrix", "read_root_object", "require_symmetric"]

#!/usr/bin/env python3
"""cutflow/1: reader and validator of the shared cutflow format (hep-statistics R10b; Part B 3.4 and R10; contracts
3.34.0). Standard library only.

A cutflow/1 document (schema contracts/schemas/cutflow.json) holds, for a rooted tree of selection steps and for each
sample, the unweighted count n, the weight sums sumw and sumw2, optional sign components, optional cross-step weight
products, optional per-bin counts and an optional event-level table (CSV, bound by its sha256). The validator checks
internal consistency only; it gives no verdict on the physics and decides no step names (hep-measurement owns them).

Rules (all findings are collected and reported together):
  CF-01 schema; every number finite; an entry that fails the entry forms is revalidated against the form its keys select;
        requiredness by sample kind (mc: generator, normalization; published: source; constant: weight_value)  rejected
  CF-02 step tree (unique names, one root of kind initial, parents named earlier), known step names in yields, weight
        products and the event table; extensions (unknown required id stops, undeclared key)               rejected
  CF-03 unweighted counts never rise along an edge (nearest ancestor with counts), also bin by bin; n_pos and n_neg
        too when no weight change is declared                                                             rejected
  CF-04 a non-negative or signed sample with a counts entry without sumw2 (never assumed equal to sumw)     incomplete
  CF-05 an entry not-provided or unknown, an absent step key, a missing n or sumw, missing bins, an event file that
        cannot be read                                                                                    incomplete
  CF-06 unit weights: sumw = sumw2 = n; constant weights c: sumw = c n, sumw2 = c^2 n; no negative component rejected
  CF-07 Cauchy-Schwarz: n = 0 gives sumw = sumw2 = 0; sumw2 >= sumw^2/n; non-negative: sumw >= 0, sumw2 <= sumw^2
  CF-08 sumw_pos - sumw_neg = sumw, sumabsw = sumw_pos + sumw_neg, n_pos + n_neg <= n; non-negative: no negatives
  CF-09 undeclared weight change: without weight_change at the child, sumw2, sumw_pos, sumw_neg, sumabsw (and sumw for
        non-negative weights) cannot rise                                                                 rejected
  CF-10 weight products: on one path, C_aa = sumw2_a, |C_ab| <= sqrt(C_aa C_bb), C_ab = sumw2_b without a change between
  CF-11 event table: sha256, columns, flags in {1, 0, empty}, an empty predicate only below a failed ancestor, unique
        keys, finite weights that agree with the declaration, recomputed aggregates (and weight products) equal to the
        stored ones, children declarations event by event                                                 rejected
  CF-12 bins: one entry per bin, bins (+ outside) add up to the totals; CF-03 to CF-09 per bin           rejected
  CF-13 published samples: no CF-04, CF-03 only where n is given, sum rules only where n is given       (scope)
  CF-14 a masked entry whose parent and siblings are unmasked is recoverable by subtraction (partition) or possibly
        recoverable (otherwise)                                                                           warning
  CF-15 declared children: partition (counts add up), disjoint (at most the parent)                     rejected
Tolerance: integers exactly; a float sum within delta = k min(1, n eps) A (eps the unit roundoff of the declared
accumulation, float64 2^-53 or float32 2^-24; k = 4, --tol-factor; A sumabsw when given, else sqrt(n sumw2) for sumw,
the value itself for non-negative sums); a rule comparing two sums uses the larger delta.

What the rules cannot catch: CF-09 sees an undeclared weight change only when it raises a quantity that cannot rise
(scale factor s on a step keeping a fraction f of the parent's sumw2: seen at least when s^2 f > 1, and also when s
times the kept fraction of sumabsw, sumw_pos, sumw_neg or, for non-negative weights, sumw exceeds 1); the event table (CF-11)
detects every change. CF-07 catches sqrt(sumw2) stored as sumw2 only when wbar^2 > w_rms/sqrt(n), or, for
non-negative weights, when sqrt(sumw2) > sumw^2 (very small weights). These limits are the
warn-only applicability conditions of the operation validate (method cutflow-consistency, tool contract
contracts/tool_contracts/cutflow.json): sum-rule-resolution, weight-change-detectable, sumw2-swap-detectable.

Library: read_cutflow(document, base_dir, tol_factor) -> (report, view); view is None for a rejected document;
consumers act on status ok, or explicitly on the complete parts of an incomplete document.
CLI: python3 contracts/cutflow.py validate FILE [--tol-factor K] [--applicability FILE]
  prints one JSON object with status, findings, tolerance, sum_rules, derived, assumption_ledger (and warnings).
Exit codes: 0 ok; 2 rejected (also a missing or unreadable FILE, bad usage, a malformed --applicability file);
3 incomplete (missing information, or the applicability declaration missing).
"""
from __future__ import annotations
if __name__ == "__main__":  # hep-research interpreter guard (tests/tools/test_python_compat.py)
    import sys as _sys
    from pathlib import Path as _Path
    _sys.dont_write_bytecode = True
    _root = str(_Path(__file__).resolve().parents[1])
    if _root not in _sys.path:
        _sys.path.insert(0, _root)
    try:
        from core.interpreter_guard import guard as _guard
    except ImportError:  # copied outside the plugin
        pass
    else:
        _guard()

import argparse
import csv
import gzip
import hashlib
import io
import json
import math
import sys
from dataclasses import dataclass, field
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from contracts.schema import Report, validate  # noqa: E402
from contracts.vocab import Vocabulary  # noqa: E402

FORMAT = "cutflow/1"
SCHEMA_FILE = "cutflow.json"
ENTRY = "contracts/cutflow.py"       # key of the declaration in core/stats/applicability_table.json
OPERATION = "validate"
KNOWN_EXTENSIONS: frozenset = frozenset()
UNIT_ROUNDOFF = {"float64": 2.0 ** -53, "float32": 2.0 ** -24}
DEFAULT_TOL_FACTOR = 4.0
WEIGHTED = ("non-negative", "signed")
EXIT = {"ok": 0, "rejected": 2, "incomplete": 3}
SUM_FIELDS = ("sumw2", "sumw_pos", "sumw_neg", "sumabsw")   # sums of non-negative terms
MAX_ROW_EXAMPLES = 3


class CutflowError(ValueError):
    """A malformed --applicability file or option (rejected, exit 2)."""


@dataclass
class CutflowView:
    """The structure of a cutflow/1 document that passed CF-01 and CF-02 (read-only helpers for consumers)."""
    document: dict
    steps: list
    parent: dict
    children: dict
    samples: list = field(default_factory=list)

    def step(self, name: str) -> dict:
        return next(s for s in self.steps if s["name"] == name)

    def sample(self, name: str) -> dict:
        return next(s for s in self.samples if s["name"] == name)

    def regions(self) -> list:
        """The steps of kind region, else the leaves of the tree, in document order."""
        names = [s["name"] for s in self.steps if s["kind"] == "region"]
        return names or [s["name"] for s in self.steps if not self.children[s["name"]]]

    def entry(self, sample: dict, step: str) -> tuple:
        """(form, value): ("counts", effective counts), ("masked", reason), or (marker, None) for missing entries
        (an absent key is not-provided)."""
        raw = sample["yields"].get(step)
        form = _form(raw)
        if form == "counts":
            return form, _effective(raw, sample)
        if form == "masked":
            return form, raw["masked"].get("reason", "blinded")
        return form, None

    def totals(self, sample: dict, step: str) -> dict | None:
        """Effective totals of a counts entry: the top-level numbers, else bins plus outside when the binning keeps
        the outside explicitly; None when they cannot be formed."""
        form, c = self.entry(sample, step)
        if form != "counts":
            return None
        if c.get("n") is not None or c.get("sumw") is not None:
            return c
        binning = self.document.get("binning") or {}
        if binning.get("outside") != "explicit" or not c.get("bins"):
            return None
        parts = [_effective(b, sample) for b in c["bins"]] + ([_effective(c["outside"], sample)] if "outside" in c else [])
        out = {}
        for key in ("n", "sumw", "sumw2"):
            vals: list = [p.get(key) for p in parts]
            if all(v is not None for v in vals):
                out[key] = sum(vals) if key == "n" else math.fsum(vals)
        return out or None


def _form(entry) -> str:
    if entry is None:
        return "not-provided"
    if "missing" in entry:
        return entry["missing"]
    if "masked" in entry:
        return "masked"
    return "counts"


def _effective(c: dict, sample: dict) -> dict:
    """Counts with sumw and sumw2 filled in where the declaration fixes them (unit: n, n; constant c: c n, c^2 n)."""
    out = dict(c)
    n = c.get("n")
    if n is not None and sample.get("weights") == "unit":
        out.setdefault("sumw", float(n))
        out.setdefault("sumw2", float(n))
    elif n is not None and sample.get("weights") == "constant" and _finite(sample.get("weight_value")):
        w = float(sample["weight_value"])
        out.setdefault("sumw", w * n)
        out.setdefault("sumw2", w * w * n)
    return out


def _finite(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _not_finite(value, path: str, rep: Report) -> None:
    """json.loads accepts NaN and Infinity; no cutflow means them (CF-01)."""
    if isinstance(value, float) and not math.isfinite(value):
        rep.add("error", path, "cutflow.cf01_not_finite", f"{value} is not a finite number")
    elif isinstance(value, dict):
        for k, v in value.items():
            _not_finite(v, f"{path}.{k}", rep)
    elif isinstance(value, list):
        for i, v in enumerate(value):
            _not_finite(v, f"{path}[{i}]", rep)


class _Checker:
    """One validation run over one document."""

    def __init__(self, document, base_dir, tol_factor: float):
        self.doc, self.base_dir, self.k = document, (Path(base_dir) if base_dir is not None else None), float(tol_factor)
        self.rep = Report()
        self.derived: dict = {}
        self.max_resolution = 0.0
        self.event_samples: set = set()

    # ------------------------------------------------------------------ tolerance
    def rel(self, n, sample: dict) -> float:
        """k min(1, n eps): the relative rounding bound of a recursive sum of n terms (n unknown: k, no power)."""
        if n is None:
            return self.k
        eps = UNIT_ROUNDOFF[sample.get("accumulation", "float64")]
        return self.k * min(1.0, n * eps)

    def d_pos(self, value, n, sample) -> float:
        return self.rel(n, sample) * abs(value)

    def d_sumw(self, c: dict, sample) -> float:
        n, a = c.get("n"), c.get("sumabsw")
        if a is None:
            a = math.sqrt(n * c["sumw2"]) if n is not None and c.get("sumw2") is not None else abs(c.get("sumw") or 0.0)
        return self.rel(n, sample) * a

    def delta(self, key: str, c: dict, sample) -> float:
        if key == "sumw":
            return self.d_sumw(c, sample)
        return self.d_pos(c.get(key) or 0.0, c.get("n"), sample)

    def err(self, path, code, msg):
        self.rep.add("error", path, f"cutflow.{code}", msg)

    def unresolved(self, path, code, msg):
        self.rep.add("unresolved", path, f"cutflow.{code}", msg)

    def warn(self, path, code, msg):
        self.rep.add("warning", path, f"cutflow.{code}", msg)

    # ------------------------------------------------------------------ CF-01, CF-02
    def schema(self) -> bool:
        vocab = Vocabulary()
        r = validate(self.doc, SCHEMA_FILE, vocab)
        findings = []
        for f in r.findings:
            if f.code == "schema.one_of" and ".yields." in f.path:
                findings.extend(self._revalidate_entry(f.path, vocab))
            else:
                findings.append(f)
        self.rep.findings.extend(findings)
        _not_finite(self.doc, "$", self.rep)
        if not self.rep.ok:
            return False
        for i, s in enumerate(self.doc["samples"]):
            p = f"$.samples[{i}]"
            if s["weights"] == "constant" and "weight_value" not in s:
                self.err(p, "cf01_weight_value_missing", "weights constant needs weight_value (the common weight c > 0)")
            if s["weights"] != "constant" and "weight_value" in s:
                self.err(f"{p}.weight_value", "cf01_weight_value_unexpected", "weight_value is only for weights constant")
            if s["kind"] == "mc":
                for key in ("generator", "normalization"):
                    if key not in s:
                        self.err(f"{p}.{key}", "cf01_mc_field_missing", f"an mc sample needs {key}")
            if s["kind"] == "published" and "source" not in s:
                self.err(f"{p}.source", "cf01_published_source_missing", "a published sample needs source (citation and table)")
            norm = s.get("normalization") or {}
            if norm.get("applied") and "kind" not in norm:
                self.err(f"{p}.normalization.kind", "cf01_normalization_kind_missing",
                         "an applied normalization names its kind (normalization_kinds)")
        return self.rep.ok

    def _revalidate_entry(self, path: str, vocab) -> list:
        """CF-01: name the field that is wrong, not only 'matches none of the entry forms'."""
        node = self.doc
        try:
            head, key = path.split(".yields.", 1)
            idx = int(head.split("[", 1)[1].rstrip("]"))
            node = self.doc["samples"][idx]["yields"][key]
        except (IndexError, KeyError, ValueError, TypeError):
            return [f for f in validate(node, {"$ref": f"{SCHEMA_FILE}#/$defs/entry"}, vocab, path=path).findings]
        form = ("missing_entry" if isinstance(node, dict) and "missing" in node else
                "masked_entry" if isinstance(node, dict) and "masked" in node else "counts_entry")
        sub = validate(node, {"$ref": f"{SCHEMA_FILE}#/$defs/{form}"}, vocab, path=path)
        return sub.findings or validate(node, {"$ref": f"{SCHEMA_FILE}#/$defs/entry"}, vocab, path=path).findings

    def structure(self) -> bool:
        steps = self.doc["steps"]
        names = [s["name"] for s in steps]
        self.parent: dict = {}
        self.children: dict[str, list[str]] = {n: [] for n in names}
        seen = set()
        roots = 0
        for i, s in enumerate(steps):
            p = f"$.steps[{i}]"
            if s["name"] in seen:
                self.err(f"{p}.name", "cf02_step_duplicate", f"step name {s['name']!r} is used twice")
            if s["parent"] is None:
                roots += 1
                if s["kind"] != "initial":
                    self.err(f"{p}.kind", "cf02_root_kind", "the root step (parent null) has kind initial")
            elif s["parent"] not in seen:
                self.err(f"{p}.parent", "cf02_parent_unknown",
                         f"parent {s['parent']!r} is not a step named earlier (steps are in topological order)")
            elif s["kind"] == "initial":
                self.err(f"{p}.kind", "cf02_initial_not_root", "only the root step has kind initial")
            seen.add(s["name"])
            self.parent.setdefault(s["name"], s["parent"])
            if s["parent"] in self.children and s["parent"] != s["name"]:
                self.children[s["parent"]].append(s["name"])
        if roots != 1:
            self.err("$.steps", "cf02_root_count", f"exactly one root step (parent null) is needed; found {roots}")
        sample_names = set()
        for i, smp in enumerate(self.doc["samples"]):
            p = f"$.samples[{i}]"
            if smp["name"] in sample_names:
                self.err(f"{p}.name", "cf02_sample_duplicate", f"sample name {smp['name']!r} is used twice")
            sample_names.add(smp["name"])
            for key in smp["yields"]:
                if key not in seen:
                    self.err(f"{p}.yields.{key}", "cf02_step_unknown", f"{key!r} is not a step of the document")
            for j, wp in enumerate(smp.get("weight_products", [])):
                for end in ("ancestor", "descendant"):
                    if wp[end] not in seen:
                        self.err(f"{p}.weight_products[{j}].{end}", "cf02_step_unknown",
                                 f"{wp[end]!r} is not a step of the document")
            ev = smp.get("events")
            for group in ("flag_columns", "step_weight_columns"):
                for key in (ev or {}).get(group, {}):
                    if key not in seen:
                        self.err(f"{p}.events.{group}.{key}", "cf02_step_unknown", f"{key!r} is not a step of the document")
        self._extensions()
        return self.rep.ok

    def _extensions(self) -> None:
        """Section 4.7: the reconstruction sidecars' three rules, with cutflow codes."""
        required = self.doc["required_extensions"]
        optional = self.doc.get("optional_extensions", [])
        for ext in required:
            if ext not in KNOWN_EXTENSIONS:
                self.err("$.required_extensions", "cf02_unknown_required_extension",
                         f"this reader does not implement the required extension {ext!r}: it stops here")
        for ext in optional:
            if ext not in KNOWN_EXTENSIONS:
                self.warn("$.optional_extensions", "cf02_unknown_optional_extension",
                          f"the optional extension {ext!r} is not implemented by this reader and was ignored")
        for key in self.doc.get("extensions", {}):
            if key not in required and key not in optional:
                self.err(f"$.extensions.{key}", "cf02_undeclared_extension",
                         f"{key!r} is in neither required_extensions nor optional_extensions")

    # ------------------------------------------------------------------ helpers over the tree
    def path_to(self, step: str) -> list:
        out = []
        while step is not None:
            out.append(step)
            step = self.parent[step]
        return out[::-1]

    def is_ancestor(self, a: str, b: str) -> bool:
        return a != b and a in self.path_to(b)

    # ------------------------------------------------------------------ per sample
    def sample_rules(self, i: int, s: dict) -> None:
        p = f"$.samples[{i}]"
        binning = self.doc.get("binning")
        nbins = len(binning["edges"]) - 1 if binning else 0
        forms = {st["name"]: _form(s["yields"].get(st["name"])) for st in self.doc["steps"]}
        published = s["kind"] == "published"
        for st in self.doc["steps"]:
            name, form = st["name"], forms[st["name"]]
            ep = f"{p}.yields.{name}"
            if form in ("not-provided", "unknown"):
                why = "absent from yields" if name not in s["yields"] else f"marked {form}"
                self.unresolved(ep, "cf05_entry_missing", f"step {name!r} of sample {s['name']!r} is {why}")
            if form != "counts":
                continue
            c = _effective(s["yields"][name], s)
            if "weight_change" in c and st["parent"] is None:
                self.err(f"{ep}.weight_change", "cf09_weight_change_at_root",
                         "a weight change is declared relative to the parent step; the root has none")
            self._presence(c, ep, s, published)
            if binning is None and ("bins" in c or "outside" in c):
                self.err(ep, "cf12_bins_without_binning", "bins or outside are given but the document declares no binning")
            if binning is not None:
                self._bins(c, ep, s, nbins, binning)
            for part, pp in self._parts(c, ep):
                self._local(part, pp, s)
            anc, clean = self._ancestor(name, forms)
            if anc is not None:
                a = _effective(s["yields"][anc], s)
                changed = "weight_change" in c
                for (cc, pp), (aa, _) in self._paired_parts(c, a, ep):
                    self._edge(cc, aa, pp, anc, s, changed, clean)
        self._children(p, s, forms)
        self._masked(p, s, forms)
        self._products(p, s, forms)
        if s.get("events"):
            self._events(i, s, forms)
        self._resolution(s, forms)

    def _presence(self, c, ep, s, published) -> None:
        weighted = s["weights"] in WEIGHTED
        for part, pp in self._parts(c, ep):
            if part is c and "n" not in c and "sumw" not in c:
                continue   # a binned entry without totals: its bins carry the numbers
            if "n" not in part and not published:
                self.unresolved(pp, "cf05_n_missing", "the unweighted count n is missing")
            if "sumw" not in part and (weighted or published):
                self.unresolved(pp, "cf05_sumw_missing", "sumw is missing for a weighted or published sample")
            if weighted and not published and "sumw2" not in part:
                self.unresolved(pp, "cf04_sumw2_missing",
                                "sumw2 is missing for a weighted sample: it is never assumed equal to sumw (R10)")

    @staticmethod
    def _parts(c: dict, ep: str):
        """The totals, each bin and the outside of a counts entry, with their paths."""
        out = [(c, ep)]
        out += [(b, f"{ep}.bins[{j}]") for j, b in enumerate(c.get("bins", []))]
        if "outside" in c:
            out.append((c["outside"], f"{ep}.outside"))
        return out

    def _paired_parts(self, c: dict, a: dict, ep: str):
        pairs = [((c, ep), (a, None))]
        cb, ab = c.get("bins", []), a.get("bins", [])
        if len(cb) == len(ab):
            pairs += [((x, f"{ep}.bins[{j}]"), (y, None)) for j, (x, y) in enumerate(zip(cb, ab))]
        if "outside" in c and "outside" in a:
            pairs.append(((c["outside"], f"{ep}.outside"), (a["outside"], None)))
        return pairs

    def _ancestor(self, name: str, forms: dict):
        """Nearest ancestor with a counts entry, and whether only not-applicable steps lie between (clean)."""
        clean, step = True, self.parent[name]
        while step is not None:
            if forms[step] == "counts":
                return step, clean
            if forms[step] != "not-applicable":
                clean = False
            step = self.parent[step]
        return None, clean

    def _bins(self, c, ep, s, nbins, binning) -> None:
        edges = binning["edges"]
        if any(b <= a for a, b in zip(edges, edges[1:])):
            return  # reported once in run()
        if "bins" not in c:
            self.unresolved(ep, "cf05_bins_missing", "the document declares a binning: every counts entry carries bins")
            return
        if len(c["bins"]) != nbins:
            self.err(f"{ep}.bins", "cf12_bins_length", f"{len(c['bins'])} bins given, the binning has {nbins}")
            return
        if "outside" in c and binning["outside"] == "dropped":
            self.err(f"{ep}.outside", "cf12_outside_with_dropped", "binning outside is dropped: no outside entry")
        tot = _effective(c, s)
        parts = [_effective(b, s) for b in c["bins"]]
        if binning["outside"] == "explicit":
            parts.append(_effective(c.get("outside", {"n": 0, "sumw": 0.0, "sumw2": 0.0}), s))
        for key in ("n", "sumw", "sumw2"):
            vals: list = [x.get(key) for x in parts]
            if tot.get(key) is None or any(v is None for v in vals):
                continue
            total = sum(vals) if key == "n" else math.fsum(vals)
            d = 0 if key == "n" else max([self.delta(key, tot, s)] + [self.delta(key, x, s) for x in parts])
            if binning["outside"] == "explicit" and abs(total - tot[key]) > d:
                self.err(ep, "cf12_bins_do_not_add_up", f"{key}: bins plus outside give {total!r}, the totals {tot[key]!r}")
            if binning["outside"] == "dropped" and total - tot[key] > d and (key != "sumw" or s["weights"] != "signed"):
                self.err(ep, "cf12_bins_exceed_totals", f"{key}: the bins give {total!r}, above the totals {tot[key]!r}")

    def _local(self, c: dict, pp: str, s: dict) -> None:
        """CF-06, CF-07, CF-08 on one counts object (totals, a bin or the outside)."""
        c = _effective(c, s)
        n, sw, sw2 = c.get("n"), c.get("sumw"), c.get("sumw2")
        if n is None and s["kind"] == "published":
            return  # CF-13: no count, no sum rule
        if s["weights"] in ("unit", "constant") and n is not None:
            w = 1.0 if s["weights"] == "unit" else float(s["weight_value"])
            for key, expect in (("sumw", w * n), ("sumw2", w * w * n)):
                if key in c and abs(c[key] - expect) > self.rel(n, s) * abs(expect):
                    self.err(f"{pp}.{key}", "cf06_declared_weights",
                             f"weights {s['weights']}: {key} must be {expect!r} (n = {n}); it is {c[key]!r}")
            for key in ("n_neg", "sumw_neg"):
                if c.get(key):
                    self.err(f"{pp}.{key}", "cf06_declared_weights", f"weights {s['weights']}: {key} must be 0")
        if n is not None and sw is not None and sw2 is not None:
            d1, d2 = self.d_sumw(c, s), self.d_pos(sw2, n, s)
            if n == 0:
                if sw != 0 or sw2 != 0:
                    self.err(pp, "cf07_cauchy_schwarz", f"n = 0 needs sumw = sumw2 = 0; they are {sw!r}, {sw2!r}")
            else:
                low = max(abs(sw) - d1, 0.0)
                if sw2 + d2 < low * low / n:
                    self.err(pp, "cf07_cauchy_schwarz",
                             f"sumw2 = {sw2!r} < sumw^2/n = {sw * sw / n!r} (Cauchy-Schwarz; a stored sqrt(sumw2)?)")
                if s["weights"] == "non-negative":
                    if sw < -d1:
                        self.err(f"{pp}.sumw", "cf07_negative_sum", f"non-negative weights: sumw = {sw!r} < 0")
                    elif sw2 - d2 > (abs(sw) + d1) ** 2:
                        self.err(pp, "cf07_cauchy_schwarz",
                                 f"non-negative weights: sumw2 = {sw2!r} > sumw^2 = {sw * sw!r}")
        pos, neg = c.get("sumw_pos"), c.get("sumw_neg")
        if pos is not None and neg is not None and sw is not None:
            d = max(self.rel(n, s) * (pos + neg), self.d_sumw(c, s))
            if abs(pos - neg - sw) > d:
                self.err(pp, "cf08_components", f"sumw_pos - sumw_neg = {pos - neg!r} differs from sumw = {sw!r}")
        if pos is not None and neg is not None and c.get("sumabsw") is not None:
            if abs(pos + neg - c["sumabsw"]) > self.rel(n, s) * max(c["sumabsw"], pos + neg):
                self.err(pp, "cf08_components", f"sumabsw = {c['sumabsw']!r} differs from sumw_pos + sumw_neg = {pos + neg!r}")
        if n is not None and (c.get("n_pos", 0) + c.get("n_neg", 0)) > n:
            self.err(pp, "cf08_components", f"n_pos + n_neg = {c.get('n_pos', 0) + c.get('n_neg', 0)} > n = {n}")
        if s["weights"] == "non-negative":
            for key in ("n_neg", "sumw_neg"):
                if c.get(key):
                    self.err(f"{pp}.{key}", "cf08_components", f"non-negative weights: {key} must be 0")

    def _edge(self, c: dict, a: dict, pp: str, anc: str, s: dict, changed: bool, clean: bool) -> None:
        """CF-03 and CF-09 between a counts object and the same object of its nearest ancestor with counts."""
        c, a = _effective(c, s), _effective(a, s)
        keys = ("n",) + (("n_pos", "n_neg") if clean and not changed else ())
        for key in keys:
            if c.get(key) is not None and a.get(key) is not None and c[key] > a[key]:
                self.err(f"{pp}.{key}", "cf03_count_rises",
                         f"{key} = {c[key]} rises above {a[key]} at the ancestor step {anc!r}")
        if changed or not clean:
            return
        keys = SUM_FIELDS + (("sumw",) if s["weights"] in ("non-negative", "unit", "constant") else ())
        for key in keys:
            if c.get(key) is None or a.get(key) is None:
                continue
            d = max(self.delta(key, c, s), self.delta(key, a, s))
            if c[key] - a[key] > d:
                self.err(f"{pp}.{key}", "cf09_undeclared_weight_change",
                         f"{key} = {c[key]!r} rises above {a[key]!r} at {anc!r} without a declared weight_change: the "
                         "weights of a subset of the parent's events cannot give a larger sum")

    def _children(self, p: str, s: dict, forms: dict) -> None:
        """CF-15 on the totals."""
        for st in self.doc["steps"]:
            decl = st.get("children")
            kids = self.children[st["name"]]
            if decl not in ("partition", "disjoint") or not kids or forms[st["name"]] != "counts":
                continue
            if any(forms[k] != "counts" for k in kids):
                continue
            par = _effective(s["yields"][st["name"]], s)
            cs = [_effective(s["yields"][k], s) for k in kids]
            changed = any("weight_change" in x for x in cs)
            where = f"{p}.yields.{st['name']}"
            if par.get("n") is not None and all(x.get("n") is not None for x in cs):
                total = sum(x["n"] for x in cs)
                if (decl == "partition" and total != par["n"]) or (decl == "disjoint" and total > par["n"]):
                    rel = "equal" if decl == "partition" else "be at most"
                    self.err(where, "cf15_children", f"children {decl}: the children's n add up to {total}; they must "
                                                     f"{rel} the parent's n = {par['n']}")
            if changed:
                continue
            for key in (("sumw", "sumw2") if decl == "partition" else ("sumw2",)):
                if par.get(key) is None or any(x.get(key) is None for x in cs):
                    continue
                total = math.fsum(x[key] for x in cs)
                d = max([self.delta(key, par, s)] + [self.delta(key, x, s) for x in cs])
                if (decl == "partition" and abs(total - par[key]) > d) or (decl == "disjoint" and total - par[key] > d):
                    self.err(where, "cf15_children", f"children {decl}: the children's {key} add up to {total!r}, the "
                                                     f"parent's is {par[key]!r}")

    def _masked(self, p: str, s: dict, forms: dict) -> None:
        """CF-14: a structural warning; the masked value is never seen."""
        for st in self.doc["steps"]:
            name, par = st["name"], st["parent"]
            if forms[name] != "masked" or par is None or forms[par] != "counts":
                continue
            sibs = [k for k in self.children[par] if k != name]
            if any(forms[k] != "counts" for k in sibs):
                continue
            decl = next(x for x in self.doc["steps"] if x["name"] == par).get("children")
            how = ("recoverable by subtraction (the parent declares children partition)" if decl == "partition" else
                   "possibly recoverable from the parent and the sibling totals")
            self.warn(f"{p}.yields.{name}", "cf14_masked_recoverable",
                      f"the masked entry of {s['name']!r} at {name!r} is {how}: its parent and siblings are unmasked")

    def _changes_between(self, a: str, b: str, s: dict, forms: dict) -> bool:
        """A weight change declared after a, up to and including b, on the path to b."""
        path = self.path_to(b)
        after = path[path.index(a) + 1:]
        return any(forms[x] == "counts" and "weight_change" in s["yields"][x] for x in after)

    def _products(self, p: str, s: dict, forms: dict) -> None:
        """CF-10 and the covariance inputs of the derived block."""
        seen = set()
        for j, wp in enumerate(s.get("weight_products", [])):
            a, b, v = wp["ancestor"], wp["descendant"], wp["value"]
            wpath = f"{p}.weight_products[{j}]"
            if (a, b) in seen:
                self.err(wpath, "cf10_duplicate", f"the pair ({a}, {b}) is given twice")
            seen.add((a, b))
            if a != b and not self.is_ancestor(a, b):
                self.err(wpath, "cf10_not_on_path", f"{a!r} is not an ancestor of {b!r}: no C_ab between them")
                continue
            if forms[a] != "counts" or forms[b] != "counts":
                continue
            ca, cb = _effective(s["yields"][a], s), _effective(s["yields"][b], s)
            if ca.get("sumw2") is None or cb.get("sumw2") is None:
                continue
            da, db = self.delta("sumw2", ca, s), self.delta("sumw2", cb, s)
            if a == b or not self._changes_between(a, b, s, forms):
                d = max(db, self.rel(cb.get("n"), s) * abs(v))
                if abs(v - cb["sumw2"]) > d:
                    self.err(wpath, "cf10_equals_sumw2", f"no weight change lies between {a!r} and {b!r}: C_ab must "
                                                         f"equal sumw2 of {b!r} = {cb['sumw2']!r}; it is {v!r}")
            elif abs(v) > math.sqrt((ca["sumw2"] + da) * (cb["sumw2"] + db)):
                self.err(wpath, "cf10_bound", f"|C_ab| = {abs(v)!r} > sqrt(C_aa C_bb) = "
                                              f"{math.sqrt(ca['sumw2'] * cb['sumw2'])!r}")
        changes = [n for n in forms if forms[n] == "counts" and "weight_change" in s["yields"][n]]
        if not changes:
            cov = "aggregate"
        elif s.get("events"):
            cov = "events"
        else:
            needed = {(a, b) for b in forms if forms[b] == "counts" for a in self.path_to(b)[:-1]
                      if forms[a] == "counts" and self._changes_between(a, b, s, forms)}
            cov = "weight-products" if needed <= seen else "insufficient"
        d = self.derived.setdefault(s["name"], {})
        d["covariance_inputs"] = cov
        d["weight_changes"] = changes

    def _resolution(self, s: dict, forms: dict) -> None:
        ns = [s["yields"][n].get("n") for n in forms if forms[n] == "counts"]
        ns = [n for n in ns if n is not None]
        if ns:
            r = self.rel(max(ns), s)
            self.max_resolution = max(self.max_resolution, r)
            self.derived.setdefault(s["name"], {})["sum_rule_relative_tolerance"] = r

    # ------------------------------------------------------------------ CF-11
    def _events(self, i: int, s: dict, forms: dict) -> None:
        ev, p = s["events"], f"$.samples[{i}].events"
        if self.base_dir is None:
            self.unresolved(f"{p}.path", "cf05_events_unreadable", "no base folder given: the event table was not read")
            return
        f = self.base_dir / ev["path"]
        try:
            raw = f.read_bytes()
        except OSError as exc:
            self.unresolved(f"{p}.path", "cf05_events_unreadable", f"the event table {ev['path']} cannot be read: {exc}")
            return
        if hashlib.sha256(raw).hexdigest() != ev["sha256"]:
            self.err(f"{p}.sha256", "cf11_sha256_mismatch", f"the sha256 of {ev['path']} differs from the declared one")
            return
        try:
            text = (gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw).decode("utf-8")
        except (OSError, EOFError, UnicodeDecodeError) as exc:
            self.err(f"{p}.path", "cf11_unreadable", f"the event table is not UTF-8 CSV (optionally gzip): {exc}")
            return
        reader = csv.DictReader(io.StringIO(text, newline=""))
        header = reader.fieldnames or []
        root = self.doc["steps"][0]["name"]
        flags, sw_cols = ev["flag_columns"], ev.get("step_weight_columns", {})
        ok = True
        cols = list(ev["key_columns"]) + list(flags.values()) + list(sw_cols.values())
        cols += [ev[k] for k in ("weight_column", "bin_column") if k in ev]
        for col in dict.fromkeys(cols):
            if col not in header:
                self.err(p, "cf11_column_missing", f"column {col!r} is not in the event table")
                ok = False
        for st in self.doc["steps"]:
            name = st["name"]
            if name != root and forms[name] != "not-applicable" and name not in flags:
                self.err(f"{p}.flag_columns", "cf11_flag_column_missing", f"step {name!r} has no flag column")
                ok = False
            change = forms[name] == "counts" and "weight_change" in s["yields"][name]
            if change and name not in sw_cols:
                self.err(f"{p}.step_weight_columns", "cf11_step_weight_column_missing",
                         f"step {name!r} declares a weight change but has no step weight column")
                ok = False
            if name in sw_cols and not change:
                self.err(f"{p}.step_weight_columns.{name}", "cf11_step_weight_undeclared",
                         f"step {name!r} has a step weight column but declares no weight change")
                ok = False
        binning = self.doc.get("binning")
        if binning and "bin_column" not in ev:
            self.err(p, "cf11_bin_column_missing", "a binned cutflow's event table names its bin_column")
            ok = False
        if not ok:
            return
        self._event_rows(p, s, forms, ev, reader, binning)
        self.event_samples.add(s["name"])

    def _event_rows(self, p, s, forms, ev, reader, binning) -> None:
        steps = self.doc["steps"]
        flags, sw_cols = ev["flag_columns"], ev.get("step_weight_columns", {})
        predicate = ev["flag_semantics"] == "predicate"
        problems: dict = {}

        def problem(code, row, msg):
            problems.setdefault(code, [0, row, msg])[0] += 1

        acc: dict[str, dict] = {st["name"]: {"n": 0, "w": [], "bins": {}} for st in steps}
        pairs = [(wp["ancestor"], wp["descendant"]) for wp in s.get("weight_products", [])]
        cross: dict[tuple, list] = {pair: [] for pair in pairs}
        decl = {st["name"]: st.get("children") for st in steps}
        child_viol: dict = {}
        keys = set()
        edges = binning["edges"] if binning else None
        wdecl, wval = s["weights"], s.get("weight_value")
        for r, row in enumerate(reader, start=2):
            key = tuple(row.get(k) for k in ev["key_columns"])
            if key in keys:
                problem("cf11_duplicate_key", r, f"key {key} occurs more than once")
            keys.add(key)
            w0 = self._weight(row, ev.get("weight_column"), r, problem, wdecl, wval)
            if w0 is None:
                continue
            surv, failed, wt = {}, {}, {}
            bad = False
            for st in steps:
                name, par = st["name"], st["parent"]
                if par is None:
                    surv[name], failed[name] = True, False
                    wt[name] = w0
                else:
                    if name in flags:
                        v = (row.get(flags[name]) or "").strip()
                        if v not in ("1", "0", ""):
                            problem("cf11_flag_value", r, f"flag {flags[name]!r} is {v!r}; flags are 1, 0 or empty")
                            bad = True
                            break
                    else:
                        v = "1"   # a not-applicable step is transparent
                    if predicate:
                        if v == "" and not failed[par]:
                            problem("cf11_empty_predicate", r, f"the predicate of {name!r} is empty although no "
                                                               "ancestor's predicate on the path is 0")
                        surv[name] = surv[par] and v == "1"
                        failed[name] = failed[par] or v == "0"
                    else:
                        if v == "":
                            problem("cf11_empty_cumulative", r, f"cumulative flag of {name!r} is empty")
                        if v == "1" and not surv[par]:
                            problem("cf11_cumulative_not_nested", r, f"survives {name!r} but not its parent {par!r}")
                        surv[name] = v == "1"
                        failed[name] = not surv[name]
                    if name in sw_cols:
                        wt[name] = self._weight(row, sw_cols[name], r, problem, wdecl, wval)
                        if wt[name] is None:
                            bad = True
                            break
                    else:
                        wt[name] = wt[par]
            if bad:
                continue
            b = None
            if edges is not None:
                b = self._bin(row.get(ev["bin_column"]), edges, r, problem)
                if b is False:
                    continue
            for st in steps:
                name = st["name"]
                if not surv[name]:
                    continue
                a = acc[name]
                a["n"] += 1
                a["w"].append(wt[name])
                if b is not None:
                    a["bins"].setdefault(b, []).append(wt[name])
                kids = self.children[name]
                if decl[name] in ("partition", "disjoint") and kids:
                    passed = sum(1 for k in kids if surv[k])
                    if (decl[name] == "partition" and passed != 1) or passed > 1:
                        child_viol.setdefault(name, [0, r])[0] += 1
            for (a_, b_) in pairs:
                if surv.get(b_):
                    cross[(a_, b_)].append(wt[a_] * wt[b_])
        for code, (count, row, msg) in sorted(problems.items()):
            self.err(f"{p}.path", code, f"{count} row(s), first at line {row}: {msg}")
        for name, (count, row) in sorted(child_viol.items()):
            self.err(f"{p}.flag_columns", "cf11_children", f"children {decl[name]} of {name!r} fails for {count} "
                                                            f"event(s), first at line {row}")
        if problems:
            return
        for st in steps:
            name = st["name"]
            if forms[name] != "counts":
                continue
            stored = _effective(s["yields"][name], s)
            self._compare(f"$.samples[{self._index(s)}].yields.{name}", stored, acc[name]["n"], acc[name]["w"], s)
            if edges is not None and stored.get("bins"):
                for j, bc in enumerate(stored["bins"]):
                    ws = acc[name]["bins"].get(j, [])
                    self._compare(f"$.samples[{self._index(s)}].yields.{name}.bins[{j}]", _effective(bc, s), len(ws), ws, s)
                if "outside" in stored:
                    ws = acc[name]["bins"].get("outside", [])
                    self._compare(f"$.samples[{self._index(s)}].yields.{name}.outside",
                                  _effective(stored["outside"], s), len(ws), ws, s)
        for j, wp in enumerate(s.get("weight_products", [])):
            pair = (wp["ancestor"], wp["descendant"])
            if pair not in cross:
                continue
            got = math.fsum(cross[pair])
            d = self.rel(acc[pair[1]]["n"], s) * max(math.fsum(abs(x) for x in cross[pair]), abs(wp["value"]))
            if abs(got - wp["value"]) > d:
                self.err(f"{p[:-len('.events')]}.weight_products[{j}]", "cf11_aggregate_mismatch",
                         f"C_ab from the event table is {got!r}; the document gives {wp['value']!r}")

    def _index(self, s: dict) -> int:
        return next(i for i, x in enumerate(self.doc["samples"]) if x is s)

    @staticmethod
    def _weight(row, col, r, problem, wdecl, wval):
        if col is None:
            return 1.0
        text = (row.get(col) or "").strip()
        try:
            w = float(text)
        except ValueError:
            problem("cf11_weight_value", r, f"weight {col!r} is {text!r}, not a number")
            return None
        if not math.isfinite(w):
            problem("cf11_weight_value", r, f"weight {col!r} is {text!r}, not finite")
            return None
        if (wdecl == "unit" and w != 1.0) or (wdecl == "constant" and w != wval) or (wdecl == "non-negative" and w < 0):
            problem("cf11_weight_declaration", r, f"weight {w!r} in {col!r} contradicts weights {wdecl}")
        return w

    @staticmethod
    def _bin(text, edges, r, problem):
        try:
            x = float((text or "").strip())
        except ValueError:
            problem("cf11_bin_value", r, f"bin value {text!r} is not a number")
            return False
        if not math.isfinite(x):
            problem("cf11_bin_value", r, f"bin value {text!r} is not finite")
            return False
        for j, (lo, hi) in enumerate(zip(edges, edges[1:])):
            if lo <= x < hi:
                return j
        return "outside"

    def _compare(self, pp: str, stored: dict, n: int, ws: list, s: dict) -> None:
        """Recomputed n (exactly) and sums (within delta of the declared accumulation) against the stored ones."""
        got = {"n": n, "sumw": math.fsum(ws), "sumw2": math.fsum(w * w for w in ws),
               "n_pos": sum(1 for w in ws if w > 0), "n_neg": sum(1 for w in ws if w < 0),
               "sumw_pos": math.fsum(w for w in ws if w > 0), "sumw_neg": -math.fsum(w for w in ws if w < 0),
               "sumabsw": math.fsum(abs(w) for w in ws)}
        a = got["sumabsw"]
        for key, value in got.items():
            if stored.get(key) is None:
                continue
            if key in ("n", "n_pos", "n_neg"):
                if stored[key] != value:
                    self.err(f"{pp}.{key}", "cf11_aggregate_mismatch",
                             f"{key} from the event table is {value}; the document gives {stored[key]}")
                continue
            d = self.rel(n, s) * max(a if key == "sumw" else abs(value), abs(stored[key]))
            if abs(stored[key] - value) > d:
                self.err(f"{pp}.{key}", "cf11_aggregate_mismatch",
                         f"{key} from the event table is {value!r}; the document gives {stored[key]!r}")

    # ------------------------------------------------------------------ run
    def run(self) -> str:
        if not isinstance(self.doc, dict) or self.doc.get("schema") != FORMAT:
            self.err("$.schema", "cf01_not_cutflow", f"not a {FORMAT} document (schema must be {FORMAT!r})")
            return "rejected"
        if not self.schema() or not self.structure():
            return "rejected"
        binning = self.doc.get("binning")
        if binning and any(b <= a for a, b in zip(binning["edges"], binning["edges"][1:])):
            self.err("$.binning.edges", "cf12_edges_not_increasing", "bin edges must increase strictly")
        for i, s in enumerate(self.doc["samples"]):
            self.sample_rules(i, s)
        if self.rep.errors:
            return "rejected"
        if any(f.severity == "unresolved" for f in self.rep.findings):
            return "incomplete"
        return "ok"


def _view(chk: _Checker) -> CutflowView:
    return CutflowView(chk.doc, list(chk.doc["steps"]), dict(chk.parent), {k: list(v) for k, v in chk.children.items()},
                       list(chk.doc["samples"]))


def _report(chk: _Checker, status: str) -> dict:
    out = {"status": status, "format": FORMAT,
           "cutflow_id": chk.doc.get("cutflow_id") if isinstance(chk.doc, dict) else None,
           "findings": [f.as_dict() for f in chk.rep.findings],
           "warnings": [f"{f.code}: {f.message}" for f in chk.rep.findings if f.severity == "warning"],
           "tolerance": {"tol_factor": chk.k, "default_tol_factor": DEFAULT_TOL_FACTOR,
                         "rule": "delta = k min(1, n eps) A; integers exactly", "unit_roundoff": dict(UNIT_ROUNDOFF)}}
    if not out["warnings"]:
        del out["warnings"]
    if status != "rejected":
        out["sum_rules"] = "weak" if chk.max_resolution > 1e-3 else "full"
        out["step_paths"] = {st["name"]: chk.path_to(st["name"]) for st in chk.doc["steps"]}
        for s in chk.doc["samples"]:
            d = chk.derived.setdefault(s["name"], {})
            d["weights"] = s["weights"]
            d["event_table_checked"] = s["name"] in chk.event_samples
            if s["kind"] == "published":
                d["uncertainty"] = {k: ("given" if isinstance(v, dict) and "uncertainty" in v else "not-given")
                                    for k, v in s["yields"].items() if _form(v) == "counts"}
            if s["weights"] in ("unit", "constant"):
                d["effective"] = {k: {x: _effective(v, s).get(x) for x in ("sumw", "sumw2")}
                                  for k, v in s["yields"].items() if _form(v) == "counts"}
        out["derived"] = chk.derived
    return out


def read_cutflow(document, base_dir=None, tol_factor: float = DEFAULT_TOL_FACTOR) -> tuple:
    """(report, view) of a parsed cutflow/1 document; base_dir is the folder of the cutflow file (event tables are
    relative to it; None: event tables are not read, CF-05). view is None for a rejected document."""
    chk = _Checker(document, base_dir, tol_factor)
    status = chk.run()
    return _report(chk, status), (_view(chk) if status != "rejected" else None)


def _applicability(report: dict, view: CutflowView, chk_derived: dict, options: dict) -> dict:
    """The warn-only conditions of the operation validate (method cutflow-consistency)."""
    from core.stats import applicability
    ctx = applicability.Context(applicability.load(ENTRY, OPERATION), options, error=CutflowError)
    resolution = max([d.get("sum_rule_relative_tolerance", 0.0) for d in chk_derived.values()] or [0.0])
    ctx.check("sum-rule-resolution", resolution)
    weighted = [s for s in view.samples if s["weights"] in WEIGHTED and s["kind"] != "published"]
    without = [s["name"] for s in weighted if not s.get("events")]
    ctx.check("weight-change-detectable", not without, evidence={"samples_without_event_table": without})
    blind = []   # samples where a stored sqrt(sumw2) would pass CF-07 at their first step with counts
    for s in weighted:
        for st in view.steps:
            form, c = view.entry(s, st["name"])
            if form == "counts" and c.get("n") and c.get("sumw") is not None and c.get("sumw2"):
                h, sq = math.sqrt(c["sumw2"]), c["sumw"] ** 2
                if not (h < sq / c["n"] or (s["weights"] == "non-negative" and h > sq)):
                    blind.append({"sample": s["name"], "step": st["name"], "wbar2_over_wrms_per_sqrt_n": sq / (c["n"] * h)})
                break
    ctx.check("sumw2-swap-detectable", not blind, evidence={"samples_where_undetectable": blind})
    return ctx.finish(report, base=report["status"])


def validate_file(path, tol_factor: float = DEFAULT_TOL_FACTOR, options: dict | None = None) -> dict:
    """The CLI's report for one file (status rejected for a missing or unreadable file)."""
    p = Path(path)
    try:
        document = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        return {"status": "rejected", "format": FORMAT, "findings": [
            {"severity": "error", "path": "$", "code": "cutflow.cf01_unreadable", "message": f"cannot read {path}: {exc}"}]}
    chk = _Checker(document, p.resolve().parent, tol_factor)
    status = chk.run()
    report = _report(chk, status)
    if status == "rejected":
        return report
    from core.stats import applicability
    return _applicability(report, _view(chk), chk.derived, options or applicability.read_options(None))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="cutflow.py", description=__doc__.split("\n\n")[0],
                                 epilog="Exit codes: 0 ok; 2 rejected; 3 incomplete. Output: one JSON object with status.")
    sub = ap.add_subparsers(dest="command", required=True)
    v = sub.add_parser("validate", help="validate one cutflow/1 document (rules CF-01 to CF-15)",
                       description="Validate a cutflow/1 document. Exit codes: 0 ok; 2 rejected (also a missing or "
                                   "unreadable FILE); 3 incomplete. Prints one JSON object with status.")
    v.add_argument("file", help="the cutflow/1 JSON document (event tables are relative to its folder)")
    v.add_argument("--tol-factor", type=float, default=DEFAULT_TOL_FACTOR, metavar="K",
                   help="factor k of the sum-rule tolerance k min(1, n eps) A (default 4; echoed in the report)")
    from core.stats import applicability
    applicability.add_argument(v)
    args = ap.parse_args(argv)
    if not _finite(args.tol_factor) or args.tol_factor <= 0:
        print(json.dumps({"status": "rejected", "format": FORMAT, "error": "--tol-factor must be a finite number > 0"}))
        return 2
    try:
        options = applicability.read_options(args.applicability, CutflowError)
        out = validate_file(args.file, args.tol_factor, options)
    except CutflowError as exc:
        print(json.dumps({"status": "rejected", "format": FORMAT, "error": str(exc)}))
        return 2
    except applicability.DeclarationMissing as exc:
        print(json.dumps({"status": "incomplete", "format": FORMAT, "error": str(exc),
                          "incomplete_reasons": ["applicability-declaration-missing"]}))
        return 3
    print(json.dumps(out, indent=1))
    return EXIT.get(out["status"], 2)


if __name__ == "__main__":
    sys.exit(main())

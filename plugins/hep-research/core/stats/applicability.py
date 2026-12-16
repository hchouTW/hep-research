"""Run-time applicability checker and assumption ledger (hep-statistics R6b). Standard library only.

A migrated operation declares its statistical applicability conditions in its tool contract
(contracts/tool_contracts/<entry stem>.json, tool contract 1.2.0, block "applicability"). core/ never reads contracts/,
so the declarations reach this module as the generated table applicability_table.json (tools/build_applicability_table.py
writes it from the contracts; its --check and tool_contract.py keep the two equal; never edit the table by hand).

Each condition names one on_fail, which maps onto the run statuses of core/status.py (no new status):
  reject    -> rejected, exit 2 (the tool's own input error is raised; no ledger beyond the error JSON)
  refuse    -> refused, exit 1 (ledger item result fail, action none, in the stdout JSON)
  fail      -> failed, exit 1 (result fail, action none)
  route     -> the status of the operation switched to (result fail, action method-switched, method_switched_to)
  calibrate -> incomplete, exit 3 when the calibration was not done (result fail, action none, incomplete_reasons
               calibration-not-done); when it was done, action calibrated (the approximation holds) or method-switched
               (the calibrated value is used); a calibration that shows the approximation fails with no calibrated value
               to replace it (result fail, action none, calibration-not-applied) or that cannot decide (result
               inconclusive, action none, calibration-undecided) is incomplete, exit 3, too (spec Part B section 3.6)
  warn      -> ok, exit 0 (result fail, action warned; the text goes into the stdout "warnings" list)
The ledger (stdout "assumption_ledger"; result_artifact.py copies it into extension.assumption_ledger) records each
condition that applied: name, source, result (pass, fail, inconclusive, not-checked), action (none, warned,
method-switched, calibrated, declared) and the evidence. The three shared conditions (davies, ensemble-consistency,
flip-flopping) are evaluated here for every operation that declares them as applying.

User input: --applicability FILE (add_argument), a JSON object with optional lists
  "overrides": [{"condition", "value" (a threshold, if threshold.overridable) or "holds" (an outcome, if
                 assumption_overridable), "justification"}],
  "declarations": [{"name", "justification"}]       (a declared check is satisfied only here),
  "decision_records": [{"ref", "sha256"}]          (the sidedness decision record, for flip-flopping),
  "evidence": [{"for": "component-closure" | "optimization-bias", "ref", "sha256"}].
An override that the declaration does not allow is a reject (exit 2). Without the option every run behaves as declared.
"holds": true lifts a failing outcome (the on_fail does not fire; the item stays result fail, action none, so the
publication gate holds it); "holds": false makes the condition fail even when the check passes or could not be made
(the on_fail fires). Status precedence when several conditions fire: refused > failed > incomplete > ok, whatever the
order of the checks.
Validated-range caps stay on --allow-outside-validated-range (core/stats/_caps.py); cap(name) returns the declared limit.

Usage in a tool:
    from core.stats import applicability
    applicability.add_argument(subparser)
    ctx = applicability.Context(applicability.load("core/stats/poisson_diagnostics.py", "cls-limit"),
                                applicability.read_options(args.applicability), error=DiagnosticsError)
    ctx.check("background-known", sigma_b)                 # warn when the background is marginalized
    ctx.flip_flopping()                                    # shared condition
    out = ctx.finish(out)                                  # assumption_ledger, warnings, status
"""
from __future__ import annotations

import json
import math
from pathlib import Path

TABLE = Path(__file__).with_name("applicability_table.json")
OPTION = "--applicability"
ON_FAIL = ("reject", "refuse", "fail", "route", "calibrate", "warn")
ON_FAIL_STATUS = {"reject": "rejected", "refuse": "refused", "fail": "failed", "calibrate": "incomplete", "warn": "ok"}
SHARED = ("davies", "ensemble-consistency", "flip-flopping")
ENSEMBLES = ("conditional-fluctuated-aux", "conditional-fixed-aux", "unconditional-prior", "plug-in")
LABEL_EVIDENCE = ("component-closure", "optimization-bias")
_RANK = {"ok": 0, "incomplete": 1, "failed": 2, "refused": 3}
CALIBRATION_REASONS = ("calibration-not-done", "calibration-not-applied", "calibration-undecided")
_table_cache: dict = {}


class ApplicabilityError(ValueError):
    """A malformed --applicability file or an override the declaration does not allow (reject, exit 2)."""


class DeclarationMissing(RuntimeError):
    """A migrated operation without a table entry: a programming error, reported as incomplete (exit 3), never ok."""


def table(path: Path = TABLE) -> dict:
    key = str(path)
    if key not in _table_cache:
        try:
            _table_cache[key] = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise DeclarationMissing(f"cannot read the applicability table {path.name}: {exc}") from None
    return _table_cache[key]


def load(entry: str, operation: str, path: Path = TABLE) -> dict:
    """The applicability block of (entry, operation) from the generated table; DeclarationMissing if absent."""
    block = (table(path).get("entries") or {}).get(entry, {}).get(operation)
    if not isinstance(block, dict):
        raise DeclarationMissing(f"no applicability declaration for {entry} {operation} in {path.name}; regenerate it "
                                 "with tools/build_applicability_table.py")
    return block


def add_argument(parser) -> None:
    parser.add_argument(OPTION, dest="applicability", default=None, metavar="FILE",
                        help="JSON with overrides (justified), declarations, decision_records and evidence for this "
                             "operation's applicability conditions (hep-statistics reference applicability.md); "
                             "every outcome is written to assumption_ledger")


def _file_ref(x, what: str) -> dict:
    if not (isinstance(x, dict) and isinstance(x.get("ref"), str) and x["ref"]
            and isinstance(x.get("sha256"), str) and len(x["sha256"]) == 64
            and all(c in "0123456789abcdef" for c in x["sha256"])):
        raise ApplicabilityError(f"{what} needs ref and a lower-case hex sha256")
    return {"ref": x["ref"], "sha256": x["sha256"]}


def read_options(path, error: type[Exception] = ApplicabilityError) -> dict:
    """Parse the --applicability file (None: no file). Raises `error` for a malformed one."""
    empty: dict[str, list] = {"overrides": [], "declarations": [], "decision_records": [], "evidence": []}
    if path is None:
        return empty
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise error(f"cannot read the applicability file {path}: {exc}") from None
    try:
        return parse_options(doc)
    except ApplicabilityError as exc:
        raise error(str(exc)) from None


def parse_options(doc) -> dict:
    if not isinstance(doc, dict) or set(doc) - {"overrides", "declarations", "decision_records", "evidence"}:
        raise ApplicabilityError("the applicability file is a JSON object with only overrides, declarations, "
                                 "decision_records and evidence")
    out: dict = {k: [] for k in ("overrides", "declarations", "decision_records", "evidence")}
    for k in out:
        if not isinstance(doc.get(k, []), list):
            raise ApplicabilityError(f"{k} must be a list")
    for o in doc.get("overrides", []):
        if not (isinstance(o, dict) and isinstance(o.get("condition"), str) and (("value" in o) != ("holds" in o))
                and set(o) <= {"condition", "value", "holds", "justification"}):
            raise ApplicabilityError("an override needs condition and exactly one of value and holds")
        if "value" in o and not _finite(o["value"]):
            raise ApplicabilityError(f"override of {o['condition']}: value must be a finite number")
        if "holds" in o and not isinstance(o["holds"], bool):
            raise ApplicabilityError(f"override of {o['condition']}: holds must be true or false")
        if "justification" in o and not (isinstance(o["justification"], str) and o["justification"].strip()):
            raise ApplicabilityError(f"override of {o['condition']}: justification must be non-empty text")
        out["overrides"].append(o)
    for d in doc.get("declarations", []):
        if not (isinstance(d, dict) and isinstance(d.get("name"), str) and set(d) <= {"name", "justification"}):
            raise ApplicabilityError("a declaration needs name (and a justification)")
        out["declarations"].append(d)
    out["decision_records"] = [_file_ref(r, "a decision record") for r in doc.get("decision_records", [])]
    for e in doc.get("evidence", []):
        if not (isinstance(e, dict) and e.get("for") in LABEL_EVIDENCE):
            raise ApplicabilityError(f"evidence needs for: one of {', '.join(LABEL_EVIDENCE)}")
        out["evidence"].append({"for": e["for"], **_file_ref(e, "evidence")})
    if len({o["condition"] for o in out["overrides"]}) != len(out["overrides"]):
        raise ApplicabilityError("a condition is overridden twice")
    return out


def _finite(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _rows(x):
    """Rows as plain lists of floats (numpy arrays, tuples and scalar rows accepted); None stays None."""
    if x is None:
        return None
    out = []
    for r in (x.tolist() if hasattr(x, "tolist") else x):
        r = r.tolist() if hasattr(r, "tolist") else r
        out.append([float(v) for v in r] if isinstance(r, (list, tuple)) else [float(r)])
    return out


def ensemble_kinds(aux=None, generation=None, conditional=None) -> set[str] | None:
    """The ensemble kinds (toy_ensemble.EnsembleSpec names) whose signature matches the generated toys: aux holds the
    auxiliary observables of each toy (None: the model has no auxiliary measurement), generation the generation-point
    parameters of each toy, conditional (optional) the conditional fit point the conditional kinds generate at. None
    when neither aux nor generation is given (the generator did not report them). A fixed generation point equal to
    conditional is conditional-*, another fixed point is plug-in; without conditional the two cannot be told apart
    (both signatures are returned)."""
    if aux is None and generation is None:
        return None
    aux, generation = _rows(aux), _rows(generation)
    if conditional is not None:
        conditional = _rows([conditional])[0]
    vary = lambda rows: rows is not None and any(r != rows[0] for r in rows[1:])  # noqa: E731
    gen_varies, aux_varies = vary(generation), vary(aux)
    if gen_varies:
        return {"unconditional-prior"}
    if conditional is not None and generation:
        at_cond = len(generation[0]) == len(conditional) and all(
            abs(a - b) <= 1e-9 * max(1.0, abs(b)) for a, b in zip(generation[0], conditional))
        if not at_cond:
            return {"plug-in"}
        if aux is None:
            return {"conditional-fixed-aux", "conditional-fluctuated-aux"}
        return {"conditional-fluctuated-aux"} if aux_varies else {"conditional-fixed-aux"}
    kinds = {"plug-in"}
    if aux is None or not aux_varies:
        kinds.add("conditional-fixed-aux")
    if aux is None or aux_varies:
        kinds.add("conditional-fluctuated-aux")
    return kinds


class Context:
    """One run of one migrated operation: evaluates its conditions and collects the ledger."""

    def __init__(self, decl: dict, options: dict | None = None, *, error: type[Exception] = ApplicabilityError):
        self.decl, self.error = decl, error
        self.options = options or read_options(None)
        self.conditions = {c["id"]: c for c in decl.get("conditions", [])}
        self.items: list[dict] = []
        self.warnings: list[str] = []
        self.fired: dict[str, str] = {}
        self.incomplete_reasons: list[str] = []
        self._status = "ok"
        self._overrides = {o["condition"]: o for o in self.options["overrides"]}
        for name, o in self._overrides.items():
            cond = self.conditions.get(name)
            if cond is None:
                raise error(f"override of {name!r}: no such applicability condition of {decl.get('method')}")
            if "value" in o and not (cond.get("threshold") or {}).get("overridable"):
                raise error(f"override of {name!r}: its threshold is not overridable (it protects numerical accuracy "
                            "or is not a threshold)")
            if "holds" in o and not cond.get("assumption_overridable"):
                raise error(f"override of {name!r}: its outcome is not overridable")
        for e in self.options["evidence"]:
            self.items.append({"name": e["for"], "source": "user-declaration", "result": "pass", "action": "none",
                               "evidence_ref": {"ref": e["ref"], "sha256": e["sha256"]},
                               "note": "evidence attached with --applicability; the publication gate resolves it"})

    @property
    def source(self) -> str:
        return f"applicability:{self.decl['method']}"

    def threshold(self, cond_id: str):
        """The threshold in use for a condition: the override value if given, else the declared default."""
        cond = self.conditions[cond_id]
        o = self._overrides.get(cond_id)
        if o is not None and "value" in o:
            return o["value"]
        return (cond.get("threshold") or {}).get("value")

    def cap(self, name: str):
        """The declared limit of a validated-range cap (the number _caps.exceed compares with)."""
        for c in self.decl.get("validated_range", []):
            if c["cap"] == name:
                return c["limit"]
        raise KeyError(f"{name!r} is not a declared cap of {self.decl.get('method')}")

    def _holds(self, cond: dict, value):
        chk = cond["check"]
        if "computed" in chk:
            if value is None:
                return None
            op = chk["op"]
            if op in ("true", "false"):
                if isinstance(value, float) and not math.isfinite(value):
                    return False  # NaN or inf is never a valid true/false outcome
                return bool(value) is (op == "true")
            if not _finite(value):
                return False  # a non-finite computed value fails the threshold check
            thr = self.threshold(cond["id"])
            return {">=": value >= thr, ">": value > thr, "<=": value <= thr, "<": value < thr}[op]
        if "static" in chk:
            c = chk["static"]
            vals = value if isinstance(value, list) else [value]
            if not vals or any(not _finite(v) for v in vals):
                return None
            return all(("min" not in c or v >= c["min"]) and ("max" not in c or v <= c["max"]) for v in vals)
        names = {d["name"] for d in self.options["declarations"]}
        return chk["declared"] in names

    def check(self, cond_id: str, value=None, *, evidence=None, calibration: dict | None = None,
              message: str | None = None) -> dict:
        """Evaluate one declared condition and record it. value: the computed number or boolean (computed check) or
        the input value(s) (static check); unused for a declared check. calibration (on_fail calibrate): None when not
        done, else {"method", "outcome": "holds" | "fails" | "undecided", "method_switched_to", ...}; "fails"
        without method_switched_to (no calibrated value replaces the approximate one) is result fail, action none,
        and "undecided" result inconclusive, action none: both make the run incomplete (exit 3). message: the
        text of a warning or refusal (default: the declared reason). A reject raises the tool's error; the other
        outcomes are returned (the item) and recorded; fired[cond_id] names the on_fail that fired."""
        cond = self.conditions[cond_id]
        override = self._overrides.get(cond_id)
        holds = self._holds(cond, value)
        forced = override is not None and override.get("holds") is False
        if forced:
            holds = False
        item: dict = {"name": cond_id, "source": self.source}
        shown = evidence if evidence is not None else (
            value if isinstance(value, (int, float, bool, str)) and "declared" not in cond["check"] else None)
        if "threshold" in cond:
            item["evidence"] = {"value": shown, "threshold": self.threshold(cond_id), "op": cond["check"].get("op")}
        elif shown is not None:
            item["evidence"] = shown
        if override is not None:
            item["override"] = ({"kind": "threshold", "default": cond["threshold"]["value"], "value": override["value"]}
                                if "value" in override else {"kind": "assumption", "holds": override["holds"]})
            if override.get("justification"):
                item["override"]["justification"] = override["justification"]
        if cond.get("summary"):
            item["summary"] = True
        if "declared" in cond["check"] and holds:
            decl = next(d for d in self.options["declarations"] if d["name"] == cond["check"]["declared"])
            item.update(result="not-checked", action="declared")
            if decl.get("justification"):
                item["justification"] = decl["justification"]
            return self._record(item)
        if holds is None:
            item.update(result="not-checked", action="none", note="the value needed for this check was not available")
            return self._record(item)
        if holds:
            item.update(result="pass", action="none")
            return self._record(item)
        item["result"] = "fail"
        if override is not None and override.get("holds") is True:
            item.update(action="none", note="the user overrode the outcome (holds); the declared on_fail did not fire")
            return self._record(item)
        return self._fire(cond, item, calibration, message)

    def _fire(self, cond: dict, item: dict, calibration, message) -> dict:
        on_fail, text = cond["on_fail"], message or cond["reason"]
        if on_fail == "reject":
            raise self.error(f"{cond['id']}: {text}")
        self.fired[cond["id"]] = on_fail
        if on_fail in ("refuse", "fail"):
            item.update(action="none", note=text)
            self._raise_status(ON_FAIL_STATUS[on_fail])
        elif on_fail == "route":
            item.update(action="method-switched", method_switched_to=cond["route_to"], note=text)
        elif on_fail == "warn":
            item.update(action="warned", note=text)
            self.warnings.append(f"{cond['id']}: {text}")
        else:  # calibrate
            if calibration is None:
                item.update(action="none", note=f"{text}; not calibrated: give {cond.get('calibration_input')}")
                self._incomplete("calibration-not-done")
            else:
                cal = {k: v for k, v in calibration.items() if k in ("method", "n_toys", "tolerance", "quantile",
                                                                       "tail_method", "verdict")}
                item["calibration"] = cal
                outcome = calibration.get("outcome")
                if outcome == "holds":
                    item["action"] = "calibrated"
                elif outcome == "fails" and calibration.get("method_switched_to"):
                    item.update(action="method-switched", method_switched_to=calibration["method_switched_to"])
                elif outcome == "fails":  # the approximation fails here and no calibrated value replaces it
                    item.update(action="none", note=f"{text}; the calibration shows the approximation does not hold "
                                                    "here and no calibrated value replaces it")
                    self._incomplete("calibration-not-applied")
                else:
                    item.update(result="inconclusive", action="none",
                                note=f"{text}; the calibration did not decide ({calibration.get('verdict')})")
                    self._incomplete("calibration-undecided")
        return self._record(item)

    def _raise_status(self, status: str) -> None:
        """Keep the worst status seen (refused > failed > incomplete > ok): independent of the order of the checks."""
        if _RANK[status] > _RANK[self._status]:
            self._status = status

    def _incomplete(self, reason: str) -> None:
        self._raise_status("incomplete")
        if reason not in self.incomplete_reasons:
            self.incomplete_reasons.append(reason)

    def _record(self, item: dict) -> dict:
        self.items = [i for i in self.items if not (i["name"] == item["name"] and i["source"] == item["source"])]
        self.items.append(item)
        return item

    # ---------------------------------------------------------------- shared conditions
    def _shared(self, name: str) -> dict | None:
        s = self.decl.get("shared", {}).get(name, {})
        return s if s.get("applies") else None

    def davies(self, scan_parameters: list[str], asymptotic_global: bool) -> dict | None:
        """Parameters undefined under H0 (scan_parameters): a global p-value or extremum over them with an asymptotic
        reference distribution fires route (to the operation's toy, scrambling or LEE method); None if not declared."""
        s = self._shared("davies")
        if s is None:
            return None
        item = {"name": "davies", "source": "shared:davies", "evidence": {"scan_parameters": list(scan_parameters)}}
        if scan_parameters and asymptotic_global:
            self.fired["davies"] = "route"
            item.update(result="fail", action="method-switched", method_switched_to=s["route_to"],
                        note="a parameter is undefined under H0: neither Wilks nor chi-bar-square holds for the global "
                             "p-value")
        else:
            item.update(result="pass", action="none")
        return self._record(item)

    def ensemble(self, declared: str, aux=None, generation=None, conditional=None, *,
                 undecidable: str | None = None) -> dict | None:
        """Whether the toys were generated as the declared ensemble kind (ensemble_kinds); a mismatch is fail.
        undecidable (text): the toys cannot show the signature (for example fewer than two toys): not checked, with
        that text as the note."""
        s = self._shared("ensemble-consistency")
        if s is None:
            return None
        if declared not in ENSEMBLES:
            raise self.error(f"unknown ensemble kind {declared!r}; one of {', '.join(ENSEMBLES)}")
        kinds = None if undecidable else ensemble_kinds(aux, generation, conditional)
        item = {"name": "ensemble-consistency", "source": "shared:ensemble-consistency",
                "evidence": {"declared": declared, "signature": sorted(kinds) if kinds is not None else None}}
        if undecidable:
            item.update(result="not-checked", action="none", note=undecidable)
        elif kinds is None:
            item.update(result="not-checked", action="none",
                        note="the generator did not report the auxiliary observables and generation points")
        elif declared in kinds:
            item.update(result="pass", action="none")
        else:
            self.fired["ensemble-consistency"] = "fail"
            item.update(result="fail", action="none", note=f"the toys were not generated as {declared}: their "
                                                            f"signature matches {', '.join(sorted(kinds))}")
            self._raise_status("failed")
        return self._record(item)

    def flip_flopping(self) -> dict | None:
        """The sidedness choice of the interval: bound to a decision record when one is given (pass, with the record
        as evidence_ref, which the publication gate verifies), otherwise not checked (the gate holds it)."""
        if self._shared("flip-flopping") is None:
            return None
        item: dict = {"name": "flip-flopping", "source": "shared:flip-flopping"}
        recs = self.options["decision_records"]
        if recs:
            item.update(result="pass", action="none", evidence_ref=dict(recs[0]),
                        note="the one-sided or two-sided choice is bound to this decision record")
        else:
            item.update(result="not-checked", action="none",
                        note="no decision record of the sidedness choice was given (--applicability "
                             "decision_records); a unified construction (Feldman-Cousins) avoids the choice")
        return self._record(item)

    def guard_item(self, item: dict | None) -> dict | None:
        """Record an item of the numerical-guard layer (source numerical-guard, for example boundary-minimum from
        fit_diagnostics.boundary_ledger_item; hep-statistics R7b). It sets no status: the guard's own verdict has
        already decided the run. None is ignored."""
        if item is None:
            return None
        if item.get("source") != "numerical-guard" or item.get("result") not in ("pass", "fail", "inconclusive",
                                                                                 "not-checked"):
            raise ValueError("a numerical-guard item needs source numerical-guard and a ledger result")
        return self._record(dict(item))

    # ---------------------------------------------------------------- output
    def ledger(self) -> list[dict]:
        return [dict(i) for i in self.items]

    def status(self, base: str = "ok") -> str:
        """The run status after the conditions: the worse of the tool's own status and what fired."""
        if base in ("rejected", "not-run"):
            return base
        if base == "refused" or self._status == "refused":
            return "refused"
        if base in _RANK and self._status in _RANK:
            return base if _RANK[base] >= _RANK[self._status] else self._status
        return base

    def finish(self, out: dict, base: str | None = None) -> dict:
        """Write assumption_ledger, warnings and the status into the tool's output dict (in place) and return it."""
        out["assumption_ledger"] = self.ledger()
        if self.warnings:
            out["warnings"] = list(out.get("warnings") or []) + [w for w in self.warnings
                                                                  if w not in (out.get("warnings") or [])]
        base = base if base is not None else out.get("status", "ok")
        status = self.status(base)
        out["status"] = status
        if status == "incomplete" and self.incomplete_reasons:
            own = list(out.get("incomplete_reasons") or [])
            if base == "incomplete" and not own:
                own = ["run-incomplete"]  # the tool's own incomplete (failed toy fits): never only a calibration
            out["incomplete_reasons"] = list(dict.fromkeys(own + self.incomplete_reasons))
        return out

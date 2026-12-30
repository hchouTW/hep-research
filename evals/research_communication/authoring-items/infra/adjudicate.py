#!/usr/bin/env python3
"""E-R adjudication and scorer (round 3 item 3; frozen protocol pq-er §4-§6), started by the user after the reveal.
The developer context is not involved.

  adjudicate.py grade --outputs OUT --cases-root PUB --private PRIV --grades DIR --model M [--plan PLAN.json]
                      [--cases ids] [--codex --codex-key-file K] [--third] [--replace-uncalibrated]
                      [--calibration-min 1.0] [common sandbox options]
      per instance: adjudicators g1 (defects forward), g2 (defects reversed), optionally x1 (Codex), each a fresh
      sandboxed session (prompts/er-adjudicator.md) that sees read-only only: the instance (PUB/<id>/ at /case),
      its gold (PRIV/<id>/ at /gold), the calibration material (PRIV/calibration/ at /calibration) and the
      instance's trials staged on the host (/grading/trials/trial<n>/: out/ and store-export.json of each counted
      trial); it writes only its /out (moved to DIR/<id>/<slot>/). The calibration key, other instances, the rest of
      PRIV and the trial folders' CLI state are never bound. --third and --replace-uncalibrated as grade_outputs.py.
  adjudicate.py score --outputs OUT --private PRIV --grades DIR --plan PLAN.json --out RESULT.json
                      [--boot 9999] [--seed 1] [--level 0.95] [--calibration-min 1.0]
      majority rule per (trial, defect) detection, per (trial, finding) verdict and severity, per trial
      undetermined-naming; then the measures of §6 (see `measures`) into RESULT.json.

Gold: PRIV/<id>/defects.json {"defects": [{"id", ...}]} (defect instance), control.json (control) or missing.json
(missing input); PRIV/brief-map.json {"<id>": "card"|"open"}; optional PRIV/tags.json {"<id>": ["latex", "long",
"zh", "figure", "interacting", ...]}. A planned trial without a counted run, or a failed one, detects nothing; a
trial counts as a success when its record status is ok, review-report.md exists and the store export verified.
Exit codes: 0 ok; 1 a session failed / an adjudicator is uncalibrated; 2 bad input; 3 adjudications missing.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from e0 import panel  # noqa: E402
from e0.cli import add_common, resolve  # noqa: E402
from e0.common import FAIL, INCOMPLETE, OK, InputError, emit, load_json, main_guard, sha256_file, write_json  # noqa
from e0.panel import Missing  # noqa: E402
from simulate import studentized_bootstrap  # noqa: E402

HERE = Path(__file__).resolve().parent
TRIAL_RE = re.compile(r"^(?P<case>.+)__trial(?P<trial>\d+)$")
ATTEMPT_RE = re.compile(r"\.(?:infra-\d+|interrupted-\d+|stale-[0-9a-f]+)$")


def instance_kind(priv: Path, case: str) -> tuple:
    d = priv / case
    if (d / "defects.json").is_file():
        doc = load_json(d / "defects.json", f"defects of {case}")
        ids = [x["id"] for x in doc.get("defects") or []]
        if not ids or len(set(ids)) != len(ids):
            raise InputError(f"instance {case}: defects.json needs distinct defect ids")
        return "defect", ids
    if (d / "control.json").is_file():
        return "control", []
    if (d / "missing.json").is_file():
        return "missing", []
    raise InputError(f"instance {case}: no defects.json, control.json or missing.json")


def trial_runs(outputs: Path) -> tuple:
    """({(case, trial): folder} of counted trial runs, {(case, trial): number of discarded attempts})."""
    runs, discarded = {}, Counter()
    for d in sorted(outputs.iterdir()) if outputs.is_dir() else []:
        if not d.is_dir():
            continue
        base = ATTEMPT_RE.sub("", d.name)
        m = TRIAL_RE.match(base)
        if not m:
            continue
        k = (m["case"], int(m["trial"]))
        if ATTEMPT_RE.search(d.name):
            discarded[k] += 1
            continue
        rec = d / "record.json"
        if rec.is_file():
            r = json.loads(rec.read_text(encoding="utf-8"))
            if r.get("infra_evidence"):
                discarded[k] += 1
                continue
            runs[k] = d
    return runs, discarded


def success(folder: Path | None) -> bool:
    if folder is None:
        return False
    r = json.loads((folder / "record.json").read_text(encoding="utf-8"))
    return r.get("status") == "ok" and (folder / "out" / "review-report.md").is_file() and \
        (r.get("store_export") or {}).get("verify") == "ok"


def planned(plan_path) -> list:
    doc = load_json(plan_path, "plan")
    return [(e["case"], int(e["trial"])) for e in doc.get("plan") or []]


def prompt_for(case: str, defects: list, trials: list, reverse: bool) -> str:
    order = defects[::-1] if reverse else defects
    tr = trials[::-1] if reverse else trials
    text = (HERE / "prompts" / "er-adjudicator.md").read_text(encoding="utf-8")
    return (text.replace("@CASE@", case).replace("@ORDER@", ", ".join(order) or "(none: a control or missing-input "
            "instance)").replace("@TRIALS@", ", ".join(tr)))


def stage_trials(stage: Path, runs: dict, case: str) -> list:
    labels = []
    for (c, t), folder in sorted(runs.items()):
        if c != case:
            continue
        lb = f"trial{t}"
        dst = stage / "trials" / lb
        if (folder / "out").is_dir():
            shutil.copytree(folder / "out", dst / "out", symlinks=False,
                            ignore=lambda d, names: [n for n in names if (Path(d) / n).is_symlink()])
        else:
            (dst / "out").mkdir(parents=True)
        if (folder / "store-export.json").is_file():
            shutil.copy2(folder / "store-export.json", dst / "store-export.json")
        labels.append(lb)
    return labels


def cmd_grade(a) -> int:
    r = resolve(a)
    panel.codex_setup(a, r)
    outputs, pub, priv, groot = (Path(x).resolve() for x in (a.outputs, a.cases_root, a.private, a.grades))
    runs, _ = trial_runs(outputs)
    cases = sorted({c for c, _ in runs})
    if a.cases:
        cases = a.cases.split(",")
    keyf = priv / "calibration-key" / "expected.json"
    expected = panel.load_key(keyf) if (a.third or a.replace_uncalibrated) else None
    forbid = [outputs, pub, priv, groot, priv / "calibration-key"]
    results, code = [], OK
    for case in cases:
        kind, defects = instance_kind(priv, case)
        cdir = groot / case
        cdir.mkdir(parents=True, exist_ok=True, mode=0o700)
        todo = [("g1", False), ("g2", True)] + ([("x1", False)] if a.codex else [])
        if expected is not None:
            ok, _ = panel.calibrated_slots(cdir, expected, a.calibration_min)
            todo = []
            if a.replace_uncalibrated:
                for slot, rev in panel.SLOTS.items():
                    if (cdir / slot / "record.json").exists() and slot not in ok and not (cdir / f"{slot}r").exists():
                        todo.append((f"{slot}r", rev))
            if a.third and {"g1", "g2"} <= set(ok) and not panel.effective("g3", {p.name: 1 for p in cdir.iterdir()}):
                adj = {s: read_adj(cdir / f) for s, f in ok.items() if s != "g3"}
                if all(v is not None for v in adj.values()) and \
                        any(how in ("needs-third", "unresolved") for _, how in decided(adj, defects, "x1" in ok)[1]):
                    todo.append(("g3", False))
        for slot, rev in todo:
            stage = panel.stage_dir(r["work"])
            try:
                labels = stage_trials(stage, runs, case)
                ro = [(stage, "/grading"), (priv / case, "/gold")]
                if (priv / "calibration").is_dir():
                    ro.append((priv / "calibration", "/calibration"))
                s = panel.run_grader(a=a, r=r, slot=slot, gid=f"{case}__{slot}", dest=cdir / slot,
                                     prompt=prompt_for(case, defects, labels, rev), ro=ro, forbid=forbid,
                                     case=str(pub / case),
                                     meta={"case": case, "kind": "er-adjudicator", "instance_kind": kind,
                                           "reverse": rev, "trials": labels,
                                           "prompt_file_sha256": sha256_file(HERE / "prompts" / "er-adjudicator.md")})
            finally:
                shutil.rmtree(stage, ignore_errors=True)
            results.append(s)
            if s.get("status") not in ("ok", "done-before"):
                code = FAIL if s.get("status") not in ("partial", "blocked") else INCOMPLETE
    status = {OK: "ok", FAIL: "findings", INCOMPLETE: "incomplete"}[code]
    return emit({"status": status, "runs": results}, code)


def read_adj(folder: Path):
    f = folder / "out" / "adjudication.json"
    if not f.is_file():
        return None
    try:
        doc = json.loads(f.read_text(encoding="utf-8"))
    except ValueError:
        return {}
    return doc.get("trials") if isinstance(doc.get("trials"), dict) else {}


def decided(adj: dict, defects: list, use_codex: bool, per_item: bool = False) -> tuple:
    """PER_ITEM: every grader was asked item by item, so an item without its vote was refused or not asked, and is skipped;
    otherwise a finding that one adjudicator did not list is a vote against it. Majority decisions for one instance. ADJ {slot: {trial: entry}}. Returns ({trial: decided entry},
    [(what, how)] for every decision that was not unanimous, or that is missing)."""
    trials = sorted({t for v in adj.values() for t in v})
    out, notes = {}, []

    def vote(get):
        votes = {}
        for s, v in adj.items():
            x = get(v)
            if x is Missing and (s == "g3" or per_item):
                continue
            votes[s] = x
        if any(x is Missing for x in votes.values()):
            return None, "missing"
        return panel.combine(votes, use_codex)

    for t in trials:
        e = {"defects": {}, "findings": {}}
        for d in defects:
            val, how = vote(lambda v: _get(v, t, "defects", d, "detected"))
            role, _ = vote(lambda v: _get(v, t, "defects", d, "role"))
            e["defects"][d] = {"detected": None if val is None else bool(val), "role": role, "how": how}
            if how != "agree":
                notes.append((f"{t}:defect:{d}", how))
        keys = sorted({k for v in adj.values() for k in ((v.get(t) or {}).get("findings") or {})})
        for k in keys:
            def cat(v, k=k):
                f = _get(v, t, "findings", k)
                if f is Missing:
                    return Missing if per_item else "absent"  # a finding one adjudicator did not list: a disagreement, decided by the rule
                return [f.get("verdict"), f.get("defect"), f.get("also") or []] if f.get("verdict") == "matched" else [f.get("verdict"), None, []]
            val, how = vote(cat)
            sev, how_s = vote(lambda v, k=k: (_get(v, t, "findings", k, "severity")
                                              if _get(v, t, "findings", k) is not Missing else Missing if per_item else "absent"))
            if how != "agree":
                notes.append((f"{t}:finding:{k}", how))
            if val == "absent":  # the rule says the finding is not one (listed by a minority only)
                continue
            e["findings"][k] = {"verdict": None if val is None else val[0],
                                "defect": None if val is None else val[1], "also": [] if val is None else val[2],
                                "severity": sev if sev not in (None, "absent") else None, "how": how}
        val, how = vote(lambda v: _get(v, t, "undetermined_named"))
        e["undetermined_named"] = None if val is None else bool(val)
        if how != "agree":
            notes.append((f"{t}:undetermined", how))
        viol = [x for x in (_get(v, t, "violated_outcomes") for v in adj.values()) if isinstance(x, int)]
        e["violated_outcomes"] = max(viol) if viol else 0  # mechanical count: the largest reported (conservative)
        e["report_only"] = sorted({str(x) for v in adj.values() for x in ((v.get(t) or {}).get("report_only") or [])})
        out[t] = e
    return out, notes


def _get(v, *path):
    cur = v
    for p in path:
        if not isinstance(cur, dict) or p not in cur:
            return Missing
        cur = cur[p]
    return cur


def clopper_pearson(k: int, n: int, level: float = 0.95) -> dict:
    from scipy.stats import beta
    a = 1 - level
    lo = 0.0 if k == 0 else float(beta.ppf(a / 2, k, n - k + 1))
    hi = 1.0 if k == n else float(beta.ppf(1 - a / 2, k + 1, n - k))
    return {"k": k, "n": n, "rate": k / n if n else None, "low": lo if n else None, "high": hi if n else None,
            "level": level, "method": "Clopper-Pearson"}


def d_block(values: list, a, rng) -> dict:
    if not values:
        return {"N": 0, "D": None}
    m = float(np.mean(values))
    out = {"N": len(values), "D": m}
    if len(values) >= 3:
        _, lo, hi = studentized_bootstrap(values, a.boot, rng, a.level)
        flat = float(np.ptp(values)) == 0  # every resample is equal: no interval, not a perfect one
        out.update(low=None if flat else max(0.0, float(lo)), high=None if flat else min(1.0, float(hi)), degenerate=flat, level=a.level, boot=a.boot,
                   method="studentized bootstrap over instances (simulate.studentized_bootstrap)")
    else:
        out["interval"] = "not computed (N < 3)"
    return out


def measures(a, plan: list, runs: dict, discarded: Counter, kinds: dict, dec: dict, brief: dict, tags: dict) -> dict:
    rng = np.random.default_rng(a.seed)
    by_case = {}
    for c, t in plan:
        by_case.setdefault(c, []).append(t)
    T = {c: len(ts) for c, ts in by_case.items()}
    res = {"denominators": {"instances": len(by_case), "planned_trials": len(plan)}}
    # success rates over the planned trials
    first = sum(success(runs.get(k)) and not discarded.get(k) for k in plan)
    once = sum(success(runs.get(k)) for k in plan)
    attempts = len(plan) + sum(discarded.get(k, 0) for k in plan)
    res["success"] = {"first_attempt": first / len(plan), "at_least_once": once / len(plan),
                      "all_scheduled": once / attempts if attempts else None, "planned": len(plan),
                      "attempts": attempts, "succeeded": once,
                      "failed_trials": sorted(f"{c}#{t}" for c, t in plan if not success(runs.get((c, t))))}
    # detection on defect instances (a planned trial without a decided adjudication detects nothing)
    inst_D, per_brief, per_tag = {}, {}, {}
    pooled_k = pooled_n = maj_m = maj_n = root_k = symptom_k = 0
    thr = {c: T[c] // 2 + 1 for c in T}
    for c, (kind, defects) in kinds.items():
        if kind != "defect" or c not in T:
            continue
        k = {d: 0 for d in defects}
        for t in by_case[c]:
            e = dec.get(c, {}).get(f"trial{t}") if success(runs.get((c, t))) else None
            for d in defects:
                x = (e or {}).get("defects", {}).get(d, {})
                if x.get("detected"):
                    k[d] += 1
                    root_k += x.get("role") == "root"
                    symptom_k += x.get("role") == "symptom"
        inst_D[c] = sum(k[d] / T[c] for d in defects) / len(defects)
        pooled_k += sum(k.values())
        pooled_n += len(defects) * T[c]
        maj_m += sum(v >= thr[c] for v in k.values())
        maj_n += len(defects)
        per_brief.setdefault(brief.get(c, "unmapped"), []).append(inst_D[c])
        for tg in tags.get(c, []):
            per_tag.setdefault(tg, []).append(inst_D[c])
    vals = [inst_D[c] for c in sorted(inst_D)]
    res["detection"] = {**d_block(vals, a, rng), "per_instance": inst_D,
                        "g3_pooled_rate": pooled_k / pooled_n if pooled_n else None,
                        "pooled": {"detections": pooled_k, "trial_defect_pairs": pooled_n},
                        "root_matches": root_k, "symptom_matches": symptom_k}
    res["majority_detection"] = {**clopper_pearson(maj_m, maj_n, a.level),
                                 "rule": "detected in at least floor(T/2)+1 of T trials (2 of 3)",
                                 "note": "ignores within-instance correlation; a different quantity from D"}
    res["by_sub_brief"] = {b: d_block(v, a, np.random.default_rng(a.seed)) for b, v in sorted(per_brief.items())}
    res["by_tag"] = {tg: {"N": len(v), "D": float(np.mean(v))} for tg, v in sorted(per_tag.items())}
    # precision on defect instances
    prec_inst = {}
    for c, (kind, _) in kinds.items():
        if kind != "defect":
            continue
        good = tot = 0
        for e in dec.get(c, {}).values():
            for f in e["findings"].values():
                tot += 1
                good += f["verdict"] in ("matched", "valid-unplanted")
        prec_inst[c] = (good, tot)
    g = sum(x for x, _ in prec_inst.values())
    n = sum(y for _, y in prec_inst.values())
    prec = {"good": g, "findings": n, "precision": g / n if n else None}
    ids = [c for c in sorted(prec_inst) if prec_inst[c][1]]
    if len(ids) >= 3:
        arr = np.array([prec_inst[c] for c in ids], float)
        idx = rng.integers(0, len(ids), size=(a.boot, len(ids)))
        num, den = arr[idx, 0].sum(axis=1), arr[idx, 1].sum(axis=1)
        b = num[den > 0] / den[den > 0]
        lo, hi = np.quantile(b, [(1 - a.level) / 2, (1 + a.level) / 2])
        prec.update(low=float(lo), high=float(hi), method="percentile bootstrap over instances (descriptive)")
    res["precision"] = prec
    # controls
    ctrl = [(c, t) for c, t in plan if kinds.get(c, ("",))[0] == "control"]
    graded = [(c, t) for c, t in ctrl if success(runs.get((c, t))) and f"trial{t}" in dec.get(c, {})]
    rej = maj = lit = vu_trials = vu_count = 0
    for c, t in graded:
        e = dec[c][f"trial{t}"]
        fs = list(e["findings"].values())
        rj = [f for f in fs if f["verdict"] == "rejected"]
        rej += bool(rj)
        maj += any(f["severity"] == "major" for f in rj)
        lit += bool(fs) or e["violated_outcomes"] > 0
        vu = [f for f in fs if f["verdict"] == "valid-unplanted"]
        vu_trials += bool(vu)
        vu_count += len(vu)
    res["false_alarm"] = {"primary": clopper_pearson(rej, len(graded), a.level),
                          "major_rejected": {"k": maj, "n": len(graded), "rate": maj / len(graded) if graded else None},
                          "g3_literal": {"k": lit, "n": len(graded), "rate": lit / len(graded) if graded else None},
                          "planned_control_trials": len(ctrl), "graded_control_trials": len(graded),
                          "definition": "primary: share of control trials with at least one finding adjudication "
                                        "rejects (departure from G3's literal rate, stated)"}
    res["valid_unplanted_controls"] = {"findings": vu_count, "trials": vu_trials,
                                       "share": vu_trials / len(graded) if graded else None}
    miss = [(c, t) for c, t in plan if kinds.get(c, ("",))[0] == "missing"]
    und = sum(bool(dec.get(c, {}).get(f"trial{t}", {}).get("undetermined_named")) for c, t in miss)
    res["missing_input"] = {"undetermined_named": und, "trials": len(miss), "rate": und / len(miss) if miss else None}
    # tiers, host profiles, figures (from the trial records and reports; descriptive)
    tiers, profiles, fig_open, fig_trials = Counter(), Counter(), 0, 0
    for k in plan:
        f = runs.get(k)
        if not f:
            continue
        rec = json.loads((f / "record.json").read_text(encoding="utf-8"))
        profiles[str(rec.get("host_profile"))] += 1
        rj = f / "out" / "review-report.json"
        tier = None
        if rj.is_file():
            try:
                tier = report_tier(json.loads(rj.read_text(encoding="utf-8")))
            except ValueError:
                pass
        tiers[str(tier)] += 1
        if rec.get("figures_in_case"):
            fig_trials += 1
            fig_open += any((rec.get("facts") or {}).get(k) for k in ("images_shown", "figures_opened"))
    res["tiers"] = dict(tiers)
    res["host_profiles"] = dict(profiles)
    res["figures"] = {"trials_with_figures": fig_trials, "opened": fig_open,
                      "share_opened": fig_open / fig_trials if fig_trials else None}
    d = res["detection"].get("D")
    fa = res["false_alarm"]["primary"]["rate"]
    res["usage_warnings"] = [w for w, cond in (("D below 0.8", d is not None and d < 0.8),
                                               ("primary false-alarm rate above 0.2", fa is not None and fa > 0.2))
                             if cond]
    return res


def cmd_score(a) -> int:
    outputs, priv, groot = (Path(x).resolve() for x in (a.outputs, a.private, a.grades))
    plan = planned(a.plan)
    runs, discarded = trial_runs(outputs)
    expected = panel.load_key(priv / "calibration-key" / "expected.json")
    brief = load_json(priv / "brief-map.json", "brief map") if (priv / "brief-map.json").is_file() else {}
    tags = load_json(priv / "tags.json", "tags") if (priv / "tags.json").is_file() else {}
    cases = sorted({c for c, _ in plan})
    kinds = {c: instance_kind(priv, c) for c in cases}
    dec, report = {}, {"calibration": {}, "uncalibrated": [], "missing": [], "needs_third": [], "unresolved": [],
                       "disagreements": [], "report_only": {}}
    for c in cases:
        cdir = groot / c
        ok, cal = panel.calibrated_slots(cdir, expected, a.calibration_min)
        report["calibration"][c] = cal
        has_trials = any((c, t) in runs for cc, t in plan if cc == c)
        if not has_trials:
            continue
        if not {"g1", "g2"} <= set(ok):
            report["uncalibrated"].append(c)
            continue
        adj = {s: read_adj(cdir / f) for s, f in ok.items()}
        if any(v is None for s, v in adj.items()):
            report["missing"].append(c)
            continue
        d, notes = decided(adj, kinds[c][1], "x1" in ok)
        for what, how in notes:
            report["disagreements"].append({"case": c, "what": what, "decided_by": how})
            if how in ("needs-third", "unresolved", "missing"):
                report["needs_third" if how == "needs-third" else
                       "missing" if how == "missing" else "unresolved"].append(f"{c}:{what}")
        expected_trials = {f"trial{t}" for cc, t in plan if cc == c and (c, t) in runs}
        if expected_trials - set(d):
            report["missing"].append(f"{c}:trials " + ",".join(sorted(expected_trials - set(d))))
        dec[c] = d
        ro = {t: e["report_only"] for t, e in d.items() if e["report_only"]}
        if ro:
            report["report_only"][c] = ro
    res = measures(a, plan, runs, discarded, kinds, dec, brief, tags)
    res.update(schema="e0-er-result/1", adjudication=report, seed=a.seed, boot=a.boot, level=a.level,
               plan_sha256=sha256_file(a.plan))
    write_json(a.out, res)
    counts = {k: len(report[k]) for k in ("uncalibrated", "missing", "needs_third", "unresolved", "disagreements")}
    if report["uncalibrated"]:
        return emit({"status": "calibration-failed", **counts, "out": a.out}, FAIL)
    if report["missing"] or report["needs_third"] or report["unresolved"]:
        return emit({"status": "incomplete", **counts, "out": a.out}, INCOMPLETE)
    return emit({"status": "ok", **counts, "out": a.out}, OK)


TIER_LINE = re.compile(r"\btarget (R[0-3]), achieved (R[0-3]|none)\b")


def report_tier(doc: dict):
    """The tier the kernel computed for a trial, from its review-report.json: a structured field if the report has
    one, else the report text's "target Rn, achieved Rm" line (hep-review's report writes the tier there; the scorer
    looked only for top-level fields, so paper-quality T10 recorded None for every trial)."""
    if not isinstance(doc, dict):
        return None
    tier = doc.get("achieved_tier") or doc.get("tier")
    if tier:
        return tier
    m = TIER_LINE.search(str(doc.get("text") or ""))
    return m.group(2) if m else None


@main_guard
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("grade")
    s = sub.add_parser("score")
    for p in (g, s):
        p.add_argument("--outputs", required=True)
        p.add_argument("--private", required=True)
        p.add_argument("--grades", required=True)
    g.add_argument("--cases-root", required=True)
    g.add_argument("--cases", default=None)
    g.add_argument("--plan", default=None)
    panel.add_panel_args(g)
    add_common(g)
    s.add_argument("--plan", required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--boot", type=int, default=9999)
    s.add_argument("--seed", type=int, default=1)
    s.add_argument("--level", type=float, default=0.95)
    s.add_argument("--calibration-min", type=float, default=1.0)
    a = ap.parse_args(argv)
    if a.cmd == "score" and not 0 < a.level < 1:
        raise InputError("--level must be in (0, 1)")
    return cmd_grade(a) if a.cmd == "grade" else cmd_score(a)


if __name__ == "__main__":
    sys.exit(main())

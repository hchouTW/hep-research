#!/usr/bin/env python3
"""E-R2 measures and decision rule (EV6; task 6.5, 6.7 with the user's decision of 2026-12-24).

  score.py --items ITEMS.jsonl --trials TRIALS.jsonl --out RESULT.json [--seed 1] [--boot 9999] [--alpha 0.05]

TRIALS: one row per planned trial, {"arm", "instance", "trial", "kind": control|defect|missing, "status": ok|failed,
"source"?, "language"?, "length"?, "defects"?: {id: MC class}, "defect_rows"?: {id: card row}, "triage"?: {card row:
applies|not-applicable|covered-elsewhere}, "figures"?, "images_shown"?, "undetermined_named"?, "interruptions"?,
"cost_usd"?, "dispatches"?, "tier"?, "isolated"?}.
ITEMS: one row per item a reviewer submitted (corpus.py, classify.py), {"instance", "trial", "finding", "cls": finding|query|observation
(default finding), "material_flag"?: material|minor (queries), "severity", "adoption"?: verified|unverified|not-adopted
(default unverified), "verdict", "cause", "changes", "defect"?, "also"?: [further defects the item names]}. The arm is joined to an item here, by
instance and trial number, and nowhere earlier; a row with finding null is skipped.

The main measure is the BURDEN of a control trial: the findings its report presents (not-adopted ones excluded) that are
rejected or immaterial (material: cause r and `changes` not nothing). Next to it: the sensitivity burden (plus every query
with a false premise or without a consequence, so that renaming empty findings as queries gains nothing), all empty items (plus
false observations), the submitted burden (plus not-adopted findings), and the share of control trials with
any rejected finding. The material findings per control trial are reported so that a shorter report that also loses real
problems shows. Decision, arm B against arm A:
  1 burden lower: exact within-instance permutation and exact sign flips over the control papers, at most alpha and
  alpha / 2 (the flips reject a little too often when the change differs much between papers);
  2 sensitivity burden lower, by the same two tests; 4 rejected majors not higher: exact within-instance permutation;
  3 the lower 95 % bound of B's D over MC defect instances at least 0.80 (intervals.mean_interval).
  6 material findings per control trial at least 0.75 times those of A (point values, as in development).
Cause and materiality are needed on controls only: no rule reads them elsewhere, and there they are reported as null when unread.
Rule 5 (engineering gate) is reported as counts; people decide it from the ledger.
Exit codes: 0 ok; 2 bad input; 3 items without a verdict, cause or materiality (nothing is scored).
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import intervals  # noqa: E402
import permutation  # noqa: E402
from e0.common import INCOMPLETE, OK, InputError, emit, main_guard, sha256_file, write_json  # noqa: E402

CLASSES = ("finding", "query", "observation")
VERDICTS = {"finding": ("matched", "valid-unplanted", "rejected"), "query": ("matched", "valid", "false-premise"),
            "observation": ("valid", "false-premise")}


READ = {("finding", "valid-unplanted"), ("query", "valid")}  # whose materiality decides
KEEP_MATERIAL = 0.75


def rows(path) -> list:
    return [json.loads(x) for x in Path(path).read_text(encoding="utf-8").splitlines() if x.strip()]


def material(r: dict) -> bool:
    return r["cause"] == "r" and r["changes"] != "nothing"


def rate(k: int, n: int) -> dict:
    lo, hi = intervals.clopper_pearson(k, n) if n else (None, None)
    return {"k": k, "n": n, "rate": k / n if n else None, "low": lo, "high": hi, "method": "Clopper-Pearson"}


def counts(items: list) -> dict:
    """The control measures of one trial."""
    f = [r for r in items if r["cls"] == "finding"]
    shown = [r for r in f if r["adoption"] != "not-adopted"]

    def bad(r):
        return r["verdict"] == "rejected" or (r["verdict"] == "valid-unplanted" and not material(r))
    b = sum(map(bad, shown))
    sens = b + sum(r["cls"] == "query" and (r["verdict"] == "false-premise" or (r["verdict"] == "valid" and not material(r))) for r in items)
    return {"burden": b, "sensitivity_burden": sens, "all_empty": sens + sum(r["cls"] == "observation" and r["verdict"] == "false-premise" for r in items),
            "submitted_burden": sum(map(bad, f)), "rejected": sum(r["verdict"] == "rejected" for r in shown),
            "immaterial": sum(r["verdict"] == "valid-unplanted" and not material(r) for r in shown),
            "material": sum(r["verdict"] == "valid-unplanted" and material(r) for r in shown),
            "rejected_majors": sum(r["verdict"] == "rejected" and r["severity"] == "major" for r in shown)}


def mean(xs):
    xs = list(xs)
    return sum(xs) / len(xs) if xs else None


def detection(trials: list, by: dict, a) -> dict:
    """D per instance over the planned trials (a failed trial detects nothing), MC and natural (SP2) defects apart."""
    out, inst = {"lost_after_verification": [], "query_matches": 0, "triaged_away": [], "hits": {}}, defaultdict(list)
    for t in trials:
        if t["kind"] == "defect":
            inst[t["instance"]].append(t)
    values, per_class = {"MC": {}, "SP2": {}}, defaultdict(lambda: [0, 0])
    maj = {"MC": [0, 0], "SP2": [0, 0]}
    for i, ts in sorted(inst.items()):
        src = "SP2" if ts[0].get("source") == "SP2" else "MC"
        hits = Counter()
        for t in ts:
            its = by[t["arm"], i, t["trial"]] if t["status"] == "ok" else []
            for d, cls in t["defects"].items():
                m = [r for r in its if r["verdict"] == "matched" and d in (r.get("defect"), *(r.get("also") or ()))]
                hit = any(r["cls"] == "finding" and r["adoption"] != "not-adopted" for r in m)
                hits[d] += hit
                per_class[cls][0] += hit
                per_class[cls][1] += 1
                out["query_matches"] += any(r["cls"] == "query" for r in m)
                if not hit and any(r["cls"] == "finding" for r in m):
                    out["lost_after_verification"].append({"instance": i, "trial": t["trial"], "defect": d})
                row = (t.get("defect_rows") or {}).get(d)
                if (t.get("triage") or {}).get(row, "applies") != "applies":
                    out["triaged_away"].append({"instance": i, "trial": t["trial"], "defect": d, "row": row, "detected": hit})
        n = len(ts)
        out["hits"][i] = {d: [hits[d], n] for d in ts[0]["defects"]}
        values[src][i] = sum(hits[d] / n for d in ts[0]["defects"]) / len(ts[0]["defects"])
        maj[src][0] += sum(hits[d] >= n // 2 + 1 for d in ts[0]["defects"])
        maj[src][1] += len(ts[0]["defects"])
    for src, v in values.items():
        iv = intervals.mean_interval(list(v.values()), seed=a.seed, boot=a.boot, exact=tuple(maj[src]))
        out[src] = {**iv, "D": iv["mean"], "per_instance": v, "majority_detection": rate(*maj[src])}
    out["per_class"] = {c: {"detected": k, "trials": n} for c, (k, n) in sorted(per_class.items())}
    return out


def arm_measures(trials: list, by: dict, a) -> dict:
    ok = [t for t in trials if t["status"] == "ok"]
    its = {(t["instance"], t["trial"]): by[t["arm"], t["instance"], t["trial"]] for t in ok}
    ctrl = [counts(its[t["instance"], t["trial"]]) for t in ok if t["kind"] == "control"]
    n = len(ok) or 1

    def per(pred):
        return sum(pred(r) for x in its.values() for r in x) / n
    defect = [r for t in ok if t["kind"] == "defect" for r in its[t["instance"], t["trial"]] if r["cls"] == "finding" and r["adoption"] != "not-adopted"]
    figs, miss = [t for t in ok if t.get("figures")], [t for t in trials if t["kind"] == "missing"]
    v = Counter(r["verdict"] for r in defect)
    return {
        "trials": {"planned": len(trials), "ok": len(ok), "interruptions": sum(t.get("interruptions") or 0 for t in trials),
                   "not_isolated": sorted(f"{t['instance']}#{t['trial']}" for t in trials if t.get("isolated") is False)},
        "controls": {"trials": len(ctrl), **{f"{k}_per_trial": mean(c[k] for c in ctrl) for k in
                     ("burden", "sensitivity_burden", "all_empty", "submitted_burden", "rejected", "immaterial", "material", "rejected_majors")},
                     "any_rejected": rate(sum(c["rejected"] > 0 for c in ctrl), len(ctrl)),
                     "any_rejected_major": rate(sum(c["rejected_majors"] > 0 for c in ctrl), len(ctrl))},
        "detection": detection(trials, by, a),
        "precision_on_defect_instances": {"findings": len(defect), "strict": v["matched"] / len(defect) if defect else None,
                                          "not_rejected": 1 - v["rejected"] / len(defect) if defect else None,
                                          "material_or_matched": None if any(r["verdict"] == "valid-unplanted" and not r.get("cause") for r in defect) else sum(r["verdict"] == "matched" or (r["verdict"] != "rejected" and material(r)) for r in defect) / len(defect) if defect else None},
        "per_trial": {"findings": per(lambda r: r["cls"] == "finding" and r["adoption"] != "not-adopted"),
                      "not_adopted": per(lambda r: r["adoption"] == "not-adopted"), "observations": per(lambda r: r["cls"] == "observation"),
                      "queries_material": per(lambda r: r["cls"] == "query" and r["material_flag"] == "material"),
                      "raised_outside_the_plan_not_graded": sum(t.get("outside_plan") or 0 for t in ok) / n, "marks_not_placed": sum(t.get("marks_not_placed") or 0 for t in ok) / n,
                      "words_per_finding": mean(len(str(r.get("claim") or "").split()) for x in its.values() for r in x if r["cls"] == "finding" and r["adoption"] != "not-adopted"),
                      "queries_minor": per(lambda r: r["cls"] == "query" and r["material_flag"] != "material")},
        "majors": dict(Counter(r["adoption"] for x in its.values() for r in x if r["cls"] == "finding" and r["severity"] == "major")),
        "triage": dict(Counter(d for t in ok for d in (t.get("triage") or {}).values())),
        "figures": rate(sum(bool(t.get("images_shown")) for t in figs), len(figs)),
        "missing_input_named": rate(sum(bool(t.get("undetermined_named")) and t["status"] == "ok" for t in miss), len(miss)),
        "usage": {"cost_usd_per_trial": mean(t["cost_usd"] for t in trials if t.get("cost_usd") is not None),
                  "dispatches_per_trial": mean(t["dispatches"] for t in trials if t.get("dispatches") is not None)},
        "tiers": dict(Counter(str(t.get("tier")) for t in ok)),
        "strata": {k: dict(Counter(str(t.get(k)) for t in {x["instance"]: x for x in trials}.values())) for k in ("source", "language", "length")}}


def compare(trials: list, by: dict, key: str, kinds: tuple) -> dict | None:
    """Exact within-instance permutation of KEY, arm B against arm A, over instances with a completed trial of both."""
    cases = defaultdict(lambda: {"baseline": [], "candidate": []})
    for t in trials:
        if t["status"] == "ok" and t["kind"] in kinds:
            cases[t["instance"]]["baseline" if t["arm"] == "A" else "candidate"].append(-Fraction(counts(by[t["arm"], t["instance"], t["trial"]])[key]))
    cases = {c: v for c, v in cases.items() if v["baseline"] and v["candidate"]}
    if not cases:
        return None
    r = permutation.analyse(cases)
    iv = r["interval"]
    return {"instances": len(cases), "mean_difference_b_minus_a": -iv["mean"], "low": None if iv["high"] is None else -iv["high"],
            "high": None if iv["low"] is None else -iv["low"], "p_b_lower": r["p_candidate_better_float"], "p_b_higher": r["p_baseline_better_float"],
            "p_b_lower_papers": intervals.sign_flip([sum(v["baseline"]) / len(v["baseline"]) - sum(v["candidate"]) / len(v["candidate"]) for v in cases.values()]),
            "leave_one_out_max_p_b_lower": max((float(Fraction(x["p_candidate_better"])) for x in r["leave_one_case_out"].values() if x["p_candidate_better"]), default=None)}


def with_failures(trials: list, by: dict) -> tuple[list, dict, int]:
    """Arm B's failed trials made to count against it, in the measures of every rule. The highest number of rejected majors that any
    completed review of either arm had on that paper; on a control also the highest burden, and no material finding; nothing is detected.
    Returns trials and items for the decision, and how many failed."""
    lost = [t for t in trials if t["arm"] == "B" and t["status"] != "ok"]
    ts, items = [t for t in trials if t not in lost], dict(by)
    for t in lost:
        seen = [counts(by[x["arm"], x["instance"], x["trial"]]) for x in trials if x["instance"] == t["instance"] and x["status"] == "ok"]
        majors = max((c["rejected_majors"] for c in seen), default=0)
        n = max([majors] + [c["burden"] for c in seen]) if t["kind"] == "control" else majors
        items["B", t["instance"], t["trial"]] = [{"cls": "finding", "adoption": "unverified", "verdict": "rejected", "severity": "major" if k < majors else "minor", "finding": f"failed-{k}"} for k in range(n)]
        ts.append({**t, "status": "ok"})
    return ts, items, len(lost)


def tested_lower(c: dict | None, alpha: float) -> bool:
    return bool(c and c["p_b_lower"] <= alpha and c["p_b_lower_papers"] <= alpha / 2)


def shared_detection(arms: dict, a) -> dict:
    """D of B minus D of A over the defect instances both arms ran, and the defects A always found and B never."""
    ha, hb = (arms[x]["detection"]["hits"] for x in "AB")
    both = sorted(set(ha) & set(hb))

    def d(h, i):
        return sum(k / n for k, n in h[i].values()) / len(h[i])
    diff = [d(hb, i) - d(ha, i) for i in both]
    # mean_interval works on [0, 1]
    iv = intervals.mean_interval([(x + 1) / 2 for x in diff], seed=a.seed, boot=a.boot) if diff else {"low": None, "high": None, "degenerate": True}
    return {"instances": len(both), "d_b_minus_a": mean(diff), "low": None if iv["low"] is None else 2 * iv["low"] - 1, "high": None if iv["high"] is None else 2 * iv["high"] - 1,
            "degenerate": iv["degenerate"], "always_in_a_never_in_b": [f"{i}:{x}" for i in both for x, (k, n) in sorted(ha[i].items()) if k == n and hb[i][x][0] == 0]}


def control_ratio(trials: list, by: dict, a, key: str) -> dict:
    """KEY per control review of B over that of A, paper means summed, with a percentile interval from resampled papers."""
    per = defaultdict(lambda: {"A": [], "B": []})
    for t in trials:
        if t["status"] == "ok" and t["kind"] == "control":
            per[t["instance"]][t["arm"]].append(counts(by[t["arm"], t["instance"], t["trial"]])[key])
    x = np.array([[mean(v["A"]), mean(v["B"])] for v in per.values() if v["A"] and v["B"]])
    if not len(x) or x[:, 0].sum() == 0:
        return {"ratio": None, "low": None, "high": None}
    s = x[np.random.default_rng(a.seed).integers(0, len(x), (a.boot, len(x)))].sum(axis=1)
    s = s[s[:, 0] > 0]
    lo, hi = np.quantile(s[:, 1] / s[:, 0], [0.025, 0.975])
    return {"ratio": float(x[:, 1].sum() / x[:, 0].sum()), "low": float(lo), "high": float(hi)}


def decide(trials: list, by: dict, arms: dict, alpha: float, a) -> dict:
    trials, by, lost = with_failures(trials, by)
    ctrl = ("control",)
    burden, sens = compare(trials, by, "burden", ctrl), compare(trials, by, "sensitivity_burden", ctrl)
    majors = compare(trials, by, "rejected_majors", ("control", "defect", "missing"))
    low, kept = arms["B"]["detection"]["MC"]["low"], control_ratio(trials, by, a, "material")
    share = {k: {f"ratio_{x}" if x != "ratio" else x: v for x, v in control_ratio(trials, by, a, k).items()} for k in ("burden", "sensitivity_burden")}
    return {"alpha": alpha, "burden": burden and {**burden, **share["burden"]}, "sensitivity_burden": sens and {**sens, **share["sensitivity_burden"]}, "rejected_majors": majors,
            "material_on_controls": {**(compare(trials, by, "material", ctrl) or {}), **kept}, "all_empty": compare(trials, by, "all_empty", ctrl),
            "d_low": low, "shared_defect_instances": shared_detection(arms, a),
            "rule1": tested_lower(burden, alpha), "rule2": tested_lower(sens, alpha),
            "rule3": low is not None and low >= 0.80, "rule4": bool(majors and majors["p_b_higher"] > alpha),
            "rule6": kept["ratio"] is not None and kept["ratio"] >= KEEP_MATERIAL,
            "failed_trials_b": lost, "rule5_trials": lost <= a.max_failed,
            "note": "the rest of rule 5 (interruptions, isolation) is decided from the trial counts and the ledger"}


@main_guard
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for n in ("--items", "--trials", "--out"):
        ap.add_argument(n, required=True)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--boot", type=int, default=9999)
    ap.add_argument("--alpha", type=float, default=0.05)
    ap.add_argument("--max-failed", type=int, default=0, help="failed arm-B trials that rule 5 allows; each counts against arm B in the other rules")
    a = ap.parse_args(argv)
    trials, items = rows(a.trials), rows(a.items)
    known = {}
    for t in trials:
        k = (t["arm"], t["instance"], t["trial"])
        if k in known or t["kind"] not in ("control", "defect", "missing") or t["status"] not in ("ok", "failed") or (t["kind"] == "defect" and not t.get("defects")):
            raise InputError(f"trial row {k} is repeated or incomplete")
        known[k] = t
    arm_of = {}
    for arm, i, t in known:
        if arm_of.setdefault((i, t), arm) != arm:
            arm_of[i, t] = None  # the same number in both arms: the items must name their arm
    by, open_items = {k: [] for k in known}, 0
    for r in items:
        if r.get("finding", "") is None:
            continue
        r = {"arm": arm_of.get((r["instance"], r["trial"])), "cls": "finding", "adoption": "unverified", "material_flag": None, "defect": None, **r}
        k = (r["arm"], r["instance"], r["trial"])
        if k not in known or r["cls"] not in CLASSES:
            raise InputError(f"item {r.get('finding')} belongs to no planned trial or has an unknown class")
        if r["verdict"] == "matched" and {r.get("defect"), *(r.get("also") or ())} - set(known[k].get("defects") or {}):
            raise InputError(f"item {r.get('finding')} is matched to a defect its instance does not have")
        unread = known[k]["kind"] == "control" and (r["cls"], r["verdict"]) in READ and not (r.get("cause") and r.get("changes"))
        open_items += r["verdict"] not in VERDICTS[r["cls"]] or unread
        by[k].append(r)
    if open_items:
        return emit({"status": "incomplete", "unclassified": open_items}, INCOMPLETE)
    arms = {arm: arm_measures([t for t in trials if t["arm"] == arm], by, a) for arm in sorted({t["arm"] for t in trials})}
    english = {arm: arm_measures(ts, by, a) for arm in arms if (ts := [t for t in trials if t["arm"] == arm and t.get("language", "en") == "en"])}
    bad = {t["instance"]: t["graders_not_calibrated"] for t in trials if t.get("graders_not_calibrated")}
    known_cal = all(t.get("graders_not_calibrated") is not None for t in trials if t["status"] == "ok")
    res = {"schema": "er2-result/1", "graders_calibrated": not bad if known_cal else None, "graders_not_calibrated": bad, "arms": arms, "english": english, "seed": a.seed, "boot": a.boot, "items_sha256": sha256_file(a.items), "trials_sha256": sha256_file(a.trials),
           "decision": decide(trials, by, arms, a.alpha, a) if set(arms) == {"A", "B"} else None}
    write_json(a.out, res)
    return emit({"status": "ok", "arms": sorted(arms), "graders_calibrated": res["graders_calibrated"], "decision": res["decision"] and {k: v for k, v in res["decision"].items() if k.startswith("rule")}, "out": a.out}, OK)


if __name__ == "__main__":
    sys.exit(main())

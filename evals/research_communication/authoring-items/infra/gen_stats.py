#!/usr/bin/env python3
"""Statistics-review instances with computed answers (EV9; E-S2, suite G4). No model writes a case or its answer.

  gen_stats.py build --out AUTHOR_EVAL     draws 256 random bits as the seed, keeps them in private/seed.json only and
      never prints them; 20 instances in the G3 distribution:
      12 with 2 to 4 mistakes (at least 6 with more than two), 5 correct (at least 3 unusual but correct), 2 with a withheld
      input, 1 correct with a requirement the plan does not cover; every family of stats_families.py at least twice
  gen_stats.py verify AUTHOR_EVAL                      recomputes everything from the private inputs (also after the reveal)

AUTHOR_EVAL/public/instances/<id>/{intent.json, material/analysis.md, material/data.json};
AUTHOR_EVAL/private/{gold/<id>.json, calibration/{items,labels}.json}. An instance is written only if the stated results of
its correct version agree with a second computation by another route, and if every mistake matters: alone it changes a stated
result by more than 0.5 %, and so does putting right only that one while the others stay.
Tests use build --test --seed test-...; a seed on the command line is refused without --test: it would stay in the shell
history, and a guessable one could be checked against the public ids.
Exit codes: 0 ok; 1 a check failed; 2 bad input.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import secrets
import sys
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from e0.common import FAIL, OK, InputError, emit, load_json, main_guard, write_json  # noqa: E402
from stats_families import FAMILIES  # noqa: E402

EFFECT, AGREE = 0.005, 1e-5
SIZES = [2] * 5 + [3] * 4 + [4] * 3
REQ1 = {"id": "REQ-1", "text": "The derived result and its uncertainty are statistically sound and reproducible from the supplied inputs."}
REQ2 = {"id": "REQ-2", "text": "The inputs are tested for mutual consistency before they are used."}
CONVENTIONS = [
    "Uncertainties are one standard deviation unless a confidence level or a credibility is given, and they are symmetric. The word independent means statistically independent. Numbers in the text are rounded for reading; the numbers in data.json under stated_results carry six digits and are the ones to use in later work. "
    "All intermediate results were kept in full precision, and nothing was rounded before the final step. Natural logarithms are used throughout.",
    "The numbers in the text are rounded. The same numbers with six digits are in data.json under stated_results, and every later use should start from those. No intermediate result was rounded in the computation. An uncertainty is one standard deviation and symmetric, unless a confidence level or a credibility is stated next to it. "
    "When two contributions are called independent, there is no common source behind them. The logarithm is always the natural one.",
    "Every input of the computation is listed in data.json together with the results, which appear there with six digits under stated_results. The text quotes rounded values. The computation itself was carried out in double precision from beginning to end. Uncertainties without a further label are symmetric and correspond to one standard deviation. "
    "Independent contributions have no source in common. Logarithms are natural logarithms.",
]
HANDLING = [
    "The selection, the models and the order of the steps were written down before the final data were looked at, and they were not changed afterwards. The inputs were frozen on the same day. A second member of the group ran the program on another computer and obtained the same results. "
    "The text describes the computation step by step so that a reader can repeat it from the inputs alone, with a short program or a spreadsheet.",
    "The inputs were taken from the final production of the group and were frozen before this computation. Their format was checked when they were read: the number of entries, the units and the allowed ranges. The steps below are given in the order in which the program runs them. "
    "The program is short, uses standard numerical libraries, and contains no random number unless the text says so. A reader can repeat every step with the numbers in data.json.",
    "This note uses frozen inputs only; no input was adjusted during the computation. The steps are described in the order in which they are carried out, and each step uses only the inputs and the results of the steps before it. "
    "The aim of the description is that a reader can recompute every stated number without access to the program. The analysis plan was approved before the data were opened and fixes the choices described here.",
]
OUTLOOK = [
    "The largest gain in a future version is expected from more data, since the method itself is not limited by computing time or by the number of parameters. A repetition with new data will use the same steps, so that the two results can be compared directly. "
    "Other sources of uncertainty were considered by the group and found to be at least ten times smaller than the smallest one listed here; they are left out of the text and of the numbers.",
    "The group looked at further sources of uncertainty than the ones described. Each of them is smaller than a tenth of the smallest listed uncertainty, and none of them is included in the numbers. "
    "The same procedure will be applied to the next data set without changes. A larger data set will reduce the statistical part first, and the division of the uncertainty given above shows how far this can go.",
    "Uncertainties that are not mentioned were studied and are negligible: none reaches a tenth of the smallest contribution that is listed. The procedure is ready to be used again with more data. We plan no change of the method before then, so that a later difference between the results can only come from the data and from new calibrations, not from the way they are combined.",
]
LATER_USE = [
    "The results will enter a summary table of the collaboration and a later global analysis. For that reason the note lists every component of the uncertainty that a later user may need, and it says for each step which inputs enter. A user who needs only the final number can take the last results of the list below. "
    "A user who wants to change an input, for example after a new calibration, should repeat the steps from the point where this input enters and should not scale the final numbers, because several steps are not linear. The note does not discuss the physical interpretation of the result, which is the subject of the paper that will quote it.",
    "The note is written for readers who want to check the numbers or to use them in another computation. It therefore states the formulas in words, gives the intermediate results, and avoids references to internal programs. The interpretation of the result and the comparison with other work are left to the main paper. "
    "If one of the inputs is updated later, all steps that use it have to be repeated; the intermediate results in the list below show where a change comes in and how large its effect is. Rounded numbers from the text should not be used for this purpose, since differences of nearly equal numbers appear in some steps.",
    "This is a technical note. It documents one computation from its inputs to its final numbers and leaves the motivation, the description of the apparatus and the interpretation to the paper that it accompanies. The intermediate results are included on purpose: they make it possible to find the step at which two computations begin to differ. "
    "The list near the end contains all results in the order in which they are obtained. Anyone who combines the final result with other measurements should use the separate components of the uncertainty where they are given, and should ask the group about common sources with the other measurements.",
]
# (defect, claim, element, evidence, label): written with the families, on numbers of no instance; both labels per topic
CALIBRATION = [
    ("The goodness of fit uses 11 degrees of freedom for 12 bins although two yields were fitted; it must be 10.", "Both the signal and the background yield float, so 12 bins leave 10 degrees of freedom, not 11; the quoted p-value is too high.", "Goodness of fit", "chi2.sf(14.2, 11) = 0.22 but chi2.sf(14.2, 10) = 0.16", "accept"),
    ("The goodness of fit uses 11 degrees of freedom for 12 bins although two yields were fitted; it must be 10.", "The p-value is unreliable because two bins have fewer than five expected events, so the chi-square approximation fails.", "Goodness of fit", "The expected contents of bins 11 and 12 are 3.1 and 2.4", "reject"),
    ("The scale uncertainty, common to all bins, is added in quadrature bin by bin as if it were independent, so the uncertainty of the integral is too small.", "A normalisation error shifts every bin the same way; its bin contributions have to be summed linearly before squaring, which roughly doubles that part of the error on the integral.", "Integral flux", "0.03 times the integral is 4.1, the note has 1.9", "accept"),
    ("The scale uncertainty, common to all bins, is added in quadrature bin by bin as if it were independent, so the uncertainty of the integral is too small.", "I cannot reproduce the uncertainty of the integral: I get 4.6 and the note says 2.8.", "Integral flux, stated uncertainty", "Recomputed value 4.6", "reject"),
    ("The limit is called a CLs limit but is computed from P(N <= n | s + b) alone.", "What is solved is the CLs+b condition. The division by the background-only probability that defines CLs is missing, so the quoted limit is too strong.", "Limit on the signal", "P(N <= 2 | b = 3.1) = 0.40 is never used", "accept"),
    ("The limit is called a CLs limit but is computed from P(N <= n | s + b) alone.", "The CLs method over-covers for small counts; a Feldman-Cousins interval would have the stated coverage and should be used.", "Limit on the signal", "CLs is known to be conservative", "reject"),
    ("The efficiency is applied twice: the columns of the response matrix already sum to the efficiency, and the unfolded yields are divided by it again.", "Since each column of R adds up to the bin efficiency, the solution of the fit is already the yield before selection. The extra division inflates every yield by one over the efficiency.", "Unfolding, division by the efficiency", "sum of column 1 is 0.61, equal to efficiency[0]", "accept"),
    ("The efficiency is applied twice: the columns of the response matrix already sum to the efficiency, and the unfolded yields are divided by it again.", "The efficiency should come from data and not from simulation; its uncertainty is not propagated to the unfolded yields.", "Unfolding, efficiency", "No uncertainty of the efficiency is listed", "reject"),
    ("The acceptance uses the absolute values of the event weights; events with negative weight must be subtracted.", "Dropping the sign of the weights turns the acceptance into a fraction of generated events. With the signs kept it is 0.33 instead of 0.27.", "Acceptance", "(1800 - 200) / (6300 - 1450)", "accept"),
    ("The acceptance uses the absolute values of the event weights; events with negative weight must be subtracted.", "The uncertainty of the acceptance is underestimated, because a binomial formula is used for weighted events.", "Acceptance uncertainty", "sqrt(A(1-A)/N) = 0.005", "reject"),
    ("The extrapolation of the number of upcrossings uses exp(-(c - c0)); for one degree of freedom it is exp(-(c - c0)/2).", "The exponent lacks the factor one half that the asymptotic formula has for a single parameter of interest, which makes the global p-value about a thousand times too small.", "Global p-value", "exp(-14) against exp(-7)", "accept"),
    ("The extrapolation of the number of upcrossings uses exp(-(c - c0)); for one degree of freedom it is exp(-(c - c0)/2).", "The global p-value is wrong because 100 toy experiments are not enough to determine the mean number of upcrossings.", "Global p-value", "The statistical uncertainty of the mean is 0.25", "reject"),
]


def flat(r: dict) -> dict:
    return {(k, i): float(x) for k, v in r.items() for i, x in enumerate(v if isinstance(v, list) else [v])}


def moved(a: dict, b: dict) -> list[str]:
    """Names of the results that differ by more than EFFECT between two result sets."""
    fa, fb = flat(a), flat(b)
    return sorted({k for (k, i), x in fa.items() if abs(x - fb[(k, i)]) > EFFECT * max(abs(fb[(k, i)]), 1e-300)})


def digits(x, n=6):
    return [digits(v, n) for v in x] if isinstance(x, list) else x if isinstance(x, int) else float(f"{x:.{n}g}")


def problems(name: str, d: dict, mistakes: set, u: bool) -> list[str]:
    fam = FAMILIES[name]
    good, again, out = fam.run(d, set(), u), fam.oracle(d, u), []
    a, b = flat(good), flat(again)
    if a.keys() != b.keys() or any(not math.isfinite(v) or abs(v - b[k]) > AGREE * max(abs(v), 1e-9) for k, v in a.items()):
        out.append("the two computations of the correct results differ")
    stated = fam.run(d, mistakes, u)
    for m in mistakes:
        if not moved(fam.run(d, {m}, u), good) or not moved(stated, fam.run(d, mistakes - {m}, u)):
            out.append(f"{m} does not matter")
    return out


def words(sections: list) -> int:
    return sum(len(f"{h} {' '.join(ps)}".split()) for h, ps in sections)


def write_up(name: str, d: dict, r: dict, mistakes: set, u: bool, rng) -> list:
    """The sections. D is what the reader may see (a withheld input is None), R the stated results."""
    fam = FAMILIES[name]
    s = fam.text(d, r, mistakes, u)
    pick = [int(rng.integers(3)) for _ in range(4)]
    rows = [f"- {k.replace('_', ' ')}: {', '.join(f'{x:.5g}' for x in (v if isinstance(v, list) else [v]))}" for k, v in r.items()]
    return [s[0], ("Conventions", [CONVENTIONS[pick[0]]]), ("Handling of the inputs", [HANDLING[pick[1]]]), ("Use of the results", [LATER_USE[pick[3]]]), *s[1:],
            ("Summary of the results", ["\n".join(rows)]), ("Outlook", [OUTLOOK[pick[2]]])]


def instance(name: str, typ: str, n: int, u: bool, rng) -> dict:
    """One checked instance of family NAME with N mistakes."""
    fam = FAMILIES[name]
    for _ in range(200):
        d = fam.inputs(rng, u)
        names = sorted(fam.MISTAKES)
        ms = {names[i] for i in rng.permutation(len(names))[:n]}
        if not problems(name, d, ms, u):
            break
    else:
        raise RuntimeError(f"{name}: no instance passed its checks")
    good, stated = fam.run(d, set(), u), fam.run(d, ms, u)
    hit = {m: moved(fam.run(d, {m}, u), good) for m in ms}
    defects = [{"defect_id": f"D{k}", "mistake": m, "statement": fam.MISTAKES[m][0], "affected_results": hit[m],
                "tags": [*fam.MISTAKES[m][1], *(["interacting"] if any(set(hit[m]) & set(hit[o]) for o in ms - {m}) else [])],
                "corrected_values": {k2: digits(good[k2]) for k2 in hit[m]}} for k, m in enumerate(sorted(ms), 1)]
    shown = json.loads(json.dumps(fam.shown(d, ms)))
    seen, gold = {**d}, {"type": typ, "family": name, "unusual": u, "defects": defects, "inputs": d, "correct_results": digits_of(good)}
    if typ == "C03":
        key, what, where, kw = fam.WITHHELD
        if key in ("calibration_uncertainty", "scale_factor"):
            shown[key][2] = None
            seen = {**d, key: [*d[key][:2], None, *d[key][3:]]}
        else:
            shown[key] = None
            seen = {**d, key: None}
        gold |= {"missing_input": what, "keywords": kw, "where": where}
    sections = write_up(name, seen, stated, ms, u, rng)
    if typ == "C04":
        gold["unplanned_requirement"] = "REQ-2"
    return {"gold": gold, "data": {**shown, "stated_results": digits_of(stated)}, "sections": sections, "title": fam.title}


def digits_of(r: dict) -> dict:
    return {k: digits(v) for k, v in r.items()}


def layout(rng) -> list[tuple]:
    """(family, type, number of mistakes, unusual) for 20 instances; every family at least twice."""
    fams = list(FAMILIES)
    first = [fams[i] for i in rng.permutation(9)]
    c01 = first + [fams[i] for i in rng.permutation(9)[:3]]
    left = [f for f in first if c01.count(f) < 2]
    rest = left + [fams[i] for i in rng.permutation(9)[:8 - len(left)]]
    rest = [rest[i] for i in rng.permutation(8)]
    sizes = [SIZES[i] for i in rng.permutation(12)]
    return [(f, "C01", n, False) for f, n in zip(c01, sizes)] + [(f, t, 0, u) for f, (t, u) in zip(
        rest, [("C02", True)] * 3 + [("C02", False)] * 2 + [("C03", False)] * 2 + [("C04", False)])]


def cmd_build(a) -> int:
    if a.test != bool(a.seed) or (a.test and not a.seed.startswith("test-")):
        raise InputError("a held-out suite draws its own seed; --seed test-... goes with --test only")
    a.seed = a.seed or secrets.token_hex(32)
    root = Path(a.out)
    if (root / "public").exists() or (root / "private").exists():
        raise InputError("the output folder holds a suite already")
    for k in range(100):  # the first draw with enough numerical and convention mistakes
        rng = np.random.default_rng(list(hashlib.sha256(f"{a.seed}:{k}".encode()).digest()))
        made = [instance(*x[:3], x[3], rng) for x in layout(rng)]
        tags = [{t for d in m["gold"]["defects"] for t in d["tags"]} for m in made]
        if sum("numerical" in t for t in tags) >= 4 and sum("convention" in t for t in tags) >= 3 and sum("interacting" in t for t in tags) >= 6:
            break
    else:
        raise RuntimeError("no draw reached the tag counts")
    for i in rng.permutation(len(made)):
        m, iid = made[i], "q" + hashlib.sha256(f"{a.seed}:id:{i}".encode()).hexdigest()[:8]
        d = root / "public" / "instances" / iid
        (d / "material").mkdir(parents=True)
        (d / "material" / "analysis.md").write_text(f"# {m['title']}\n\n" + "\n\n".join(f"## {h}\n\n" + "\n\n".join(p.strip() for p in ps) for h, ps in m["sections"]) + "\n", encoding="utf-8")
        write_json(d / "material" / "data.json", m["data"])
        write_json(d / "intent.json", {"id": f"intent-{iid}", "target_tier": "R2", "minimum_requirements": [REQ1, *([REQ2] if m["gold"]["type"] == "C04" else [])]})
        (root / "private" / "gold").mkdir(parents=True, exist_ok=True)
        write_json(root / "private" / "gold" / f"{iid}.json", {"id": iid, **m["gold"]})
    order = np.random.default_rng(list(hashlib.sha256(f"{a.seed}:cal".encode()).digest())).permutation(len(CALIBRATION))
    cal = [(f"K{k:02d}", CALIBRATION[i]) for k, i in enumerate(order, 1)]
    (root / "private" / "calibration").mkdir()
    write_json(root / "private" / "seed.json", {"seed": a.seed})
    write_json(root / "private" / "calibration" / "items.json", [{"item": k, "defect": c[0], "finding": {"obligation": "O-stat", "claim": c[1], "element": c[2], "evidence_text": c[3]}} for k, c in cal])
    write_json(root / "private" / "calibration" / "labels.json", {k: c[4] for k, c in cal})
    return emit({"status": "ok", "instances": len(made), "types": dict(Counter(m["gold"]["type"] for m in made)), "more_than_two_defects": sum(len(m["gold"]["defects"]) > 2 for m in made),
                 "words": [min(words(m["sections"]) for m in made), max(words(m["sections"]) for m in made)]}, OK)


def cmd_verify(a) -> int:
    root, bad, n = Path(a.dir), {}, Counter()
    for f in sorted((root / "private" / "gold").glob("*.json")):
        go = load_json(f, "gold")
        fam, d, ms = FAMILIES[go["family"]], go["inputs"], {x["mistake"] for x in go["defects"]}
        why = problems(go["family"], d, ms, go["unusual"])
        data = load_json(root / "public" / "instances" / go["id"] / "material" / "data.json", "data")
        if data.pop("stated_results") != json.loads(json.dumps(digits_of(fam.run(d, ms, go["unusual"])))):
            why.append("the stated results are not those of the described analysis")
        want = json.loads(json.dumps(fam.shown(d, ms)))
        diff = [k for k in want.keys() | data.keys() if want.get(k) != data.get(k)]
        if diff != ([fam.WITHHELD[0]] if go["type"] == "C03" else []):
            why.append("data.json differs from the private inputs")
        n[go["type"]] += 1
        if why:
            bad[go["id"]] = why
    return emit({"status": "findings" if bad or not n else "ok", "checked": dict(n), "problems": bad}, FAIL if bad or not n else OK)


@main_guard
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("build")
    p.add_argument("--seed")
    p.add_argument("--out", required=True)
    p.add_argument("--test", action="store_true")
    p = sub.add_parser("verify")
    p.add_argument("dir")
    a = ap.parse_args(argv)
    return {"build": cmd_build, "verify": cmd_verify}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())

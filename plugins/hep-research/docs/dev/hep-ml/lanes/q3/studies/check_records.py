#!/usr/bin/env python3
"""Compare the section "Training labels from data" with the records of lane Q3 (rows D2 and D3 of the card).

Usage: check_records.py PLUGIN_ROOT SOURCES [--page FILE]
SOURCES: folder with <arXiv number>/paper.pdf of the recorded version. Needs pdftotext.
Prints JSON; exit 0 without problems, 1 with problems, 2 for bad input.
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]


def flat(text):
    for glyph, plain in (("ﬁ", "fi"), ("ﬂ", "fl"), ("ﬀ", "ff"), ("’", "'")):
        text = text.replace(glyph, plain)
    return re.sub(r"\s+", " ", re.sub(r"(?<=[a-z])-\n(?=[a-z])", "", text))


def printed_numbers(result):
    """What the section prints, built from the result of the study: row of a table or words of a sentence."""
    c, s, e, more, sizes = (result[k] for k in ("contamination", "sweights", "exact", "more_features", "sizes"))
    rows = []
    for label, key in (("none", "0.0"), ("10%", "0.1"), ("30%", "0.3")):
        cells = []
        for size in ("2000", "20000"):
            row = c[f"{size}/{key}"]
            cells.append(f"{row['auc_mean']:.3f} ± {row['auc_sd']:.3f}")
        rows.append(f"| {label} | {cells[0]} | {cells[1]} |")
    for label, key in (("True labels", "true labels"), ("Sample as label, sWeights ignored", "labels as they are"), ("the same, only events in the mass window", "mass window"),
                       ("`abs-train-signed-eval`", "abs"), ("`drop`", "drop"), ("`resample`", "resample"), ("Averaged sWeights", "average")):
        cells = [f"{ways[key]['auc_mean']:.3f} ± {ways[key]['auc_sd']:.3f}" if key in ways else "-" for ways in (s, *more.values())]
        rows.append(f"| {label} | {' | '.join(cells)} |")
    v = e["varying_purity"]
    rows += [f"{100 * result['negative_fraction']:.0f}% of the sWeights are negative", f"{100 * result['window_purity']:.0f}% of its events are signal",
             f"{100 * result['average_outside_0_1']:.0f}% of the predictions", "AUC of {:.3f} with that feature, {:.3f} with only a copy of it (noise of a tenth of its range), and {:.3f} without both".format(*v["training"].values()),
             "the AUC was {:.3f} for 3,200 pure events, {:.3f} for 5,000 at 10% and {:.3f} for 20,000 at 30%".format(
                 *(row["auc_mean"] for row in (sizes["3200/0.0"], sizes["5000/0.1"], c["20000/0.3"]))),
             "with 20 it lost {:.3f} in AUC where the averaged weights lost {:.3f}".format(*(more["20"][k]["loss_mean"] for k in ("resample", "average"))),
             f"by {abs(e['mean_of_signal_feature']['0.2']):.2f} standard deviations"]
    for key, words in (("mass linear, low against high", "linear dependence in {} of {} toys by the first call"),
                       ("mass linear, near against far", "({} of {} by the second)"),
                       ("mass symmetric, near against far", "symmetric about the peak in {} of {} by the second"),
                       ("mass symmetric, low against high", "({} of {} by the first)"), ("mass none, either", "{} of {} toys without dependence were flagged"),
                       ("tag linked, one class", "found the link in {} of {} toys"), ("tag none, one class", "flagged {} of {} toys without a link"),
                       ("tag none, classes pooled", "flagged {} of {} toys that had no link"),
                       ("tag linked 0.25, loose without tight", "With the input at 0.25 it found {} of {}"), ("tag linked 0.25, loose with tight", "but {} of {} when the loose"),
                       ("tag linked, tight and loose brought together", "flagged {} of {} toys whose link came from that variable"),
                       ("tag linked twice, tight and loose brought together", "and {} of {} with a second link"),
                       ("tag linked, classes brought together", "({} of {} toys still flagged)")):
        rows.append(words.format(*result["checks"][key][:2]))
    return rows


def card_rows(result):
    """Rows R2, R3, R5, R6, W1 to W3, W5 and P1 to P5 of the card: their tolerance against the result of the study."""
    c, k, e = result["contamination"], result["checks"], result["exact"]

    def share(name):
        return k[name][0] / k[name][1]
    rows = {"R2": c["20000/0.1"]["loss_mean"] <= 0.005, "R5": e["varying_purity"]["auc_mixture"] < e["varying_purity"]["auc_pure"] - 0.001,
            "W1": k["mass linear, low against high"][0] >= 95 and k["mass symmetric, near against far"][0] >= 95,
            "W2": k["mass none, either"][0] <= 0.05 * k["mass none, either"][1],
            "W3": all(abs(b["average"] - b["posterior"]) < 4 * b["se"] for b in e["average_of_sweights"]),
            "P1": k["tag linked, one class"][0] >= 95 and k["tag none, one class"][0] <= 0.05 * k["tag none, one class"][1],
            "P2": k["tag none, classes pooled"][0] == k["tag none, classes pooled"][1],
            "P3": share("tag linked, tight and loose brought together") <= 0.05 and share("tag linked twice, tight and loose brought together") >= 0.95,
            "P4": share("tag linked, classes brought together") >= 0.95,
            "P5": all(share(f"tag linked {link}, loose with tight") < share(f"tag linked {link}, loose without tight") for link in (0.4, 0.25))}
    v = e["varying_purity"]
    with_it, copy, without = v["training"].values()
    rows["R6"] = copy <= with_it + 0.001 and abs(without - v["auc_pure"]) <= 0.001
    # W5: the default of the page is the averaged weights, by the rule of the card
    four, twenty = result["sweights"], result["more_features"]["20"]
    rows["W5"] = twenty["average"]["loss_mean"] < twenty["resample"]["loss_mean"] and four["average"]["loss_mean"] <= four["resample"]["loss_mean"] + 0.002
    fine = True
    for x in result["efficiencies"]:
        e1, e2, one, two = x["mixed_one"], x["mixed_two"], x["true_one"], x["true_two"]
        s1, s2 = ((v * (1 - v) / x["events"]) ** 0.5 for v in (e1, e2))
        error = (0.81 * s1 ** 2 + 0.01 * s2 ** 2) ** 0.5 / 0.8, (0.81 * s2 ** 2 + 0.01 * s1 ** 2) ** 0.5 / 0.8
        fine &= abs(e1 - (0.9 * one + 0.1 * two)) < 4 * s1 and abs(e2 - (0.1 * one + 0.9 * two)) < 4 * s2
        fine &= abs(x["corrected_one"] - one) < 4 * error[0] and abs(x["corrected_two"] - two) < 4 * error[1]
        fine &= (e1 - 0.1) / 0.9 <= one <= e1 / 0.9
    rows["R3"] = fine
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("root", type=Path)
    parser.add_argument("sources", type=Path)
    parser.add_argument("--page", type=Path)
    args = parser.parse_args()
    page_file = args.page or args.root / "skills/hep-ml/references/data-strategy.md"
    try:
        page = flat(re.search(r"\n## Training labels from data\n(.*?)(?=\n## |\Z)", page_file.read_text(encoding="utf-8"), re.S).group(1))
        claims = json.loads((HERE / "sources-and-claims.json").read_text(encoding="utf-8"))
        result = json.loads((HERE / "studies" / "label-study-result.json").read_text(encoding="utf-8"))
        problems = []
        rows = printed_numbers(result)
        problems += [f"not on the page: {row}" for row in rows if flat(row) not in page]
        met = card_rows(result)
        problems += [f"row {name} of the card is not met" for name, good in met.items() if not good]
        known = {s["arxiv"]: s for s in claims["sources"]}
        cited = set(re.findall(r"arXiv:(\d{4}\.\d{4,5})", page))
        problems += [f"arXiv:{n} is on one side only" for n in cited ^ set(known)]
        phrases = 0
        for number, source in known.items():
            def pdf_page(k):
                return subprocess.run(["pdftotext", "-f", str(k), "-l", str(k), str(args.sources / number / "paper.pdf"), "-"], check=True,
                                      capture_output=True, text=True, timeout=60).stdout
            if f"arXiv:{number}{source['version']}" not in pdf_page(1):
                problems.append(f"arXiv:{number}: the PDF is not {source['version']}")
            for claim in source["claims"]:
                for phrase in claim["phrases"]:
                    phrases += 1
                    if phrase not in flat(pdf_page(claim["pdf_page"])):
                        problems.append(f"arXiv:{number} p. {claim['pdf_page']}: not found: {phrase}")
    except (OSError, ValueError, KeyError, AttributeError, subprocess.SubprocessError) as error:
        print(json.dumps({"ok": False, "error": repr(error)}))
        return 2
    print(json.dumps({"ok": not problems, "numbers_checked": len(rows), "card_rows": met, "phrases_checked": phrases, "problems": problems}, indent=1, ensure_ascii=False))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())

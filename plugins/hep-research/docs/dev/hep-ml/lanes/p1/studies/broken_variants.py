#!/usr/bin/env python3
"""Break the page or the links of lane P1 on purpose and check that a test or check_records.py fails each time.

Usage: broken_variants.py PLUGIN_ROOT SOURCES BASE WORK_FOLDER
Works on a copy in WORK_FOLDER (must not exist). Prints JSON; exit 0 when the unchanged copy passes and every variant is caught.
"""
import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

PAGE = "hep-ml/references/detector-signal-ml.md"
DETECTOR = "hep-detector/references/"


def swap(before, after, count=1):
    def change(text):
        if before not in text:
            raise SystemExit(f"variant does not apply: {before!r}")
        return text.replace(before, after, count)
    return change


def exchange(one, two):
    def change(text):
        if text.count(one) != 1 or text.count(two) != 1:
            raise SystemExit(f"variant does not apply: {one!r}, {two!r}")
        return text.replace(one, "\0").replace(two, one).replace("\0", two)
    return change


def empty_section(text):
    return re.sub(r"(\n## Cluster and hit splitting\n).*?(?=\n## )", r"\1\nIn preparation.\n", text, flags=re.S)


def move_limit(text):
    start = text.index("- **Channels not seen in training:**")
    end = text.index("- **Saturated pulses**")
    return text[:start] + text[end:] + "\n" + text[start:end]


ANCHOR = "detector-signal-ml.md#"
# name -> (file, change, the test that must fail; "records" = check_records.py)
VARIANTS = {
    "link to the old target": (DETECTOR + "silicon-hit-reconstruction.md", swap(ANCHOR + "cluster-and-hit-splitting", "multivariate-analysis-bdt-nn.md"), "handoff"),
    "link without anchor": (DETECTOR + "cherenkov-ring-reconstruction.md", swap(ANCHOR + "learned-particle-identification", "detector-signal-ml.md"), "handoff"),
    "link to a wrong section": (DETECTOR + "readout-digitization-and-overlay.md", swap(ANCHOR + "learned-digitization", ANCHOR + "waveforms"), "handoff"),
    "hand-off without a link": (DETECTOR + "front-end-electronics-and-signal-processing.md", swap(" ([waveforms](../../hep-ml/references/detector-signal-ml.md#waveforms))", ""), "handoff"),
    "old link in the page on many samples": (DETECTOR + "multisample-pid-and-reference-pdfs.md", swap(ANCHOR + "learned-particle-identification", "multivariate-analysis-bdt-nn.md"), "handoff"),
    "link lost in the page on transition radiation": (DETECTOR + "transition-radiation-detectors.md", swap("[learned particle identification](../../hep-ml/references/detector-signal-ml.md#learned-particle-identification),\n", ""), "handoff"),
    "hand-off that is not in the list": (DETECTOR + "muon-systems.md", swap("\n## ", "\nLearned muon identification is hep-ml's.\n\n## "), "handoff"),
    "last digit of the pile-up table": (PAGE, swap("| 0.793 | 1.708 | 2.15 |", "| 0.793 | 1.709 | 2.15 |"), "pile_up"),
    "pedestal run with the pile-up": (PAGE, swap("| Pedestal run | 0.793 | 1.708 | 2.15 | 0.00 |", "| Pedestal run | 0.793 | 0.793 | 1.00 | 0.00 |"), "by_simulation"),
    "last digit of the shared noise": (PAGE, swap("is 1.84 times", "is 1.85 times"), "shared_by_channels"),
    "section emptied": (PAGE, empty_section, "handoff"),
    "last digit of the edge table": (PAGE, swap("| −0.26 | 0.75 | 0.73 |", "| −0.26 | 0.76 | 0.73 |"), "flat_spectrum"),
    "last digit of the correlation table": (PAGE, swap("| 2.24 | 2.01 | 2.04 |", "| 2.24 | 2.02 | 2.04 |"), "correlated_identification_variables"),
    "sign of the correlation": (PAGE, swap("| −0.3 | 2.24", "| 0.3 | 2.24"), "correlated_identification_variables"),
    "last digit of the filter table": (PAGE, swap("| Correlated | 0.825 | 1.232 |", "| Correlated | 0.825 | 1.233 |"), "wrong_noise"),
    "limit moved to another section": (PAGE, move_limit, "limits_stand"),
    "broken link in the page": (PAGE, swap("(sequence-models.md)", "(sequence-model.md)"), "links_of_the_page"),
    "last digit of a network result": (PAGE, swap("1.51 (0.02)", "1.50 (0.02)"), "records"),
    "old value of a network result": (PAGE, swap("| 4.93 (0.06) |", "| 4.38 (0.06) |"), "records"),
    "coverage on other channels": (PAGE, swap("| 62% (4%) |", "| 68% (4%) |", 2), "records"),
    "limit of the asset": (PAGE, swap("about 82% of", "about 68% of"), "records"),
    "timing limit moved away": (PAGE, swap("no advantage of the network", "a result"), "limits_stand"),
    "uncertainty of the test channels": (PAGE, swap("an uncertainty of 0.06 on", "an uncertainty of 0.09 on"), "records"),
    "rows of the network and of the nominal filter exchanged": (PAGE, exchange("1.58 (0.17) | 1.85 (0.11)", "2.23 (0.27) | 2.11 (0.06)"), "records"),
    "columns of the channel table exchanged": (PAGE, swap("| 1.58 (0.17) | 1.85 (0.11) |", "| 1.85 (0.11) | 1.58 (0.17) |"), "records"),
    "heads of the channel table exchanged": (PAGE, swap("| Channels of training | 200 other channels |", "| 200 other channels | Channels of training |"), "records"),
    "heads of the noise table exchanged": (PAGE, exchange("Network: resolution / matched filter", "Network: pull width"), "records"),
    "heads of the two-pulse table exchanged": (PAGE, swap("| Network | Template fit |", "| Template fit | Network |"), "records"),
    "columns of the noise table exchanged": (PAGE, swap("| 1.51 (0.02) | 1.54 (0.01) |", "| 1.54 (0.01) | 1.51 (0.02) |"), "records"),
    "timing ratios exchanged": (PAGE, exchange("1.006 (0.002)", "1.020 (0.004)"), "records"),
    "probability of the absent pulse": (PAGE, swap("at the probability 0.5 about", "at the probability 0.9 about"), "records"),
    "sigma of the filter in the two-pulse example": (PAGE, swap("σ_F = 0.793;", "σ_F = 0.825;"), "records"),
    "coverage of the first amplitude": (PAGE, swap("about 74% for the first", "about 68% for the first"), "records"),
    "levels of saturation exchanged": (PAGE, exchange("cut at 12", "cut at 14"), "records"),
    "bins left out without a word": (PAGE, swap("The bins 3-4 and 4-5, left out here, are like 5-6.\n", ""), "limits_stand"),
    "no rule for a reference that is as good": (PAGE, swap("**Where the filter or a converged fit is as good, use it**", "A network is flexible"), "limits_stand"),
    "deployment without the rule": (PAGE, swap("- Use a network only where it is needed ([rule](#the-reference-to-beat)), and then", "- Start with"), "limits_stand"),
    "own pulses without a way to train on them": (PAGE, swap("Your own pulses with a predicted σ go through its function `train_regressor` in Python, without weights,", "Train on your own pulses in the same way,"), "limits_stand"),
    "command line without its limit": (PAGE, swap(" but gives a value without σ and cannot train", " and can train"), "limits_stand"),
    "amplitudes of the channel example": (PAGE, swap("amplitudes 0 to 50 in", "amplitudes 0 to 20 in"), "records"),
    "spreads of the channel example exchanged": (PAGE, swap("gain spread 5%, shape spread 10%", "gain spread 10%, shape spread 5%"), "records"),
    "correlation of the noise example": (PAGE, swap("correlation 0.7 per sample", "correlation 0.5 per sample"), "records"),
    "pulse of the examples": (PAGE, swap("peak at 1.8 sampling", "peak at 2.8 sampling"), "records"),
    "amplitudes of the saturation example": (PAGE, swap("(synthetic, amplitudes 0 to 20 in", "(synthetic, amplitudes 0 to 50 in"), "records"),
    "ranges of the two-pulse example": (PAGE, swap("delay flat from 0 to 6", "delay flat from 0 to 8"), "records"),
    "ranges of the timing comparison": (PAGE, swap("amplitudes 5 to\n20", "amplitudes 1 to\n20"), "records"),
    "saturation without its levels": (PAGE, swap(" and samples cut at 12 in\n  the test,", ""), "limits_stand"),
    "network result without a record": (PAGE, swap("### Overlapping pulses\n", "### Overlapping pulses\n\nThe error is 3.32 (0.04) and 71% (2%).\n"), "records"),
    "publication without a record": (PAGE, swap("arXiv:1704.07983v2", "arXiv:1704.07984v2"), "records"),
    "wrong version of a publication": (PAGE, swap("arXiv:2510.11469v3", "arXiv:2510.11469v2"), "records"),
    "publication outside its block": (PAGE, swap("## Deliverables\n", "## Deliverables\n\nSee arXiv:2205.05084v2.\n"), "records"),
    "phrase that the source does not contain": (None, swap("splits about 71%", "splits about 81%"), "records"),
}


def failed_tests(lane, skills):
    lane.PAGE, lane.DETECTOR = skills / PAGE, skills / DETECTOR
    result = unittest.TestResult()
    unittest.defaultTestLoader.loadTestsFromTestCase(lane.LaneP1Tests).run(result)
    return sorted(case.id().rsplit(".", 1)[-1] for case, _ in result.failures + result.errors), result.testsRun


def main() -> int:
    if len(sys.argv) != 5:
        print(__doc__)
        return 2
    root, sources, base, work = Path(sys.argv[1]).resolve(), sys.argv[2], sys.argv[3], Path(sys.argv[4]).resolve()
    sys.path.insert(0, str(root))
    from tests.skills.hep_ml import test_lane_p1 as lane
    work.mkdir(parents=True)
    skills = work / "skills"
    shutil.copytree(root / "skills", skills, ignore=shutil.ignore_patterns("__pycache__"))
    records = root / "docs/dev/hep-ml/lanes/p1"

    def check(claims):
        return subprocess.run([sys.executable, "-B", str(records / "studies/check_records.py"), str(root), sources, base, "--page",
                               str(skills / PAGE), "--claims", str(claims)], capture_output=True, text=True, timeout=120).returncode
    original = records / "sources-and-claims.json"
    failed, ran = failed_tests(lane, skills)
    report = {"unchanged": {"tests_run": ran, "failed": failed, "records_exit": check(original)}, "variants": {}}
    good = ran > 0 and not failed and report["unchanged"]["records_exit"] == 0
    for name, (file, change, wanted) in VARIANTS.items():
        target = skills / file if file else work / "claims.json"
        before = target.read_text(encoding="utf-8") if file else original.read_text(encoding="utf-8")
        after = change(before)
        target.write_text(after, encoding="utf-8")
        if wanted == "records":
            code = check(original if file else target)
            caught, by = code == 1, f"check_records.py exit {code}"
        else:
            by = failed_tests(lane, skills)[0]
            caught = any(wanted in failure for failure in by)
        target.write_text(before, encoding="utf-8")
        report["variants"][name] = {"caught": caught, "by": by}
        good = good and caught and after != before
    print(json.dumps({"ok": good, "caught": sum(v["caught"] for v in report["variants"].values()), "of": len(VARIANTS), **report}, indent=1))
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())

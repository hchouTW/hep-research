#!/usr/bin/env python3
"""Search a revision for traces of the parked lanes H, K and L (rows A1 to A3 and A6 of the card).

Usage: parked_traces.py REPOSITORY [--revision REV] [--before REV]
Names, routes, options, headings and stubs are looked for in every tracked file, except in the records below docs/dev/hep-ml/ and in
the stored results of evals/. With --before the registered scripts of the two revisions are compared, and the test modules named for the
backends must exist. Prints JSON; exit 0 when nothing is found and nothing is missing.
"""
import argparse
import json
import re
import subprocess
import sys

PLUGIN = "plugins/hep-research/"
TOOLS = ("omnifold_train", "weak_supervision_tests", "compare_quantized_scores")
RECORDS = [":!" + PLUGIN + "docs/dev/hep-ml", ":!evals/behavior/results", ":!evals/routing/results"]
HEP_ML = [PLUGIN + "skills/hep-ml", PLUGIN + "tests/skills/hep_ml", PLUGIN + "tests/skills/test_cli_robustness.py"]
SEARCHES = {
    "names": ("|".join(TOOLS), RECORDS),
    "spelled with hyphens": ("|".join(t.replace("_", "-") for t in TOOLS), RECORDS),
    "classes of the tests": ("OmnifoldTrain|WeakSupervisionTests|CompareQuantizedScores", RECORDS),
    "headings and anchors": ("(Null and injection tests|OmniFold training tool|Comparing a quantized model)|"
                             "#(null-and-injection-tests|omnifold-training-tool|comparing-a-quantized-model)", RECORDS),
    "options": ("--(measured|quantized|tolerances)\\b", HEP_ML),
    "shared checks and fixtures": ("stub_problems|\\bscore_pair_problems|scored_sample_other_tool", RECORDS),
    "stubs": ("not-implemented", [PLUGIN + "skills/hep-ml", PLUGIN + "tests/skills/hep_ml", ":!" + PLUGIN + "tests/skills/hep_ml/test_interfaces.py"]),
}
KNOWN = {PLUGIN + "skills/hep-ml/assets/inference.py": "belongs to join JN-6; goes when it has landed",
         PLUGIN + "tests/skills/hep_ml/test_interfaces.py": "WAITING, the exception for that file; goes with it"}


def git(repository, *arguments):
    return subprocess.run(["git", "-C", repository, *arguments], capture_output=True, text=True)


def content(repository, revision, path):
    done = git(repository, "show", f"{revision}:{path}")
    if done.returncode:
        raise SystemExit(done.stderr)
    return done.stdout


def registered(repository, revision):
    return {s["path"] for s in json.loads(content(repository, revision, PLUGIN + "tools/skill_scripts.json"))["scripts"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("repository")
    parser.add_argument("--revision", default="HEAD")
    parser.add_argument("--before")
    args = parser.parse_args()
    args.repository = git(args.repository, "rev-parse", "--show-toplevel").stdout.strip()  # the paths below start there
    found = {}
    for title, (pattern, where) in SEARCHES.items():
        done = git(args.repository, "grep", "-nIE", "-e", pattern, args.revision, "--", *where)
        if done.returncode not in (0, 1):
            raise SystemExit(done.stderr)
        found[title] = [":".join(line.split(":", 3)[1:3]) for line in done.stdout.splitlines()]
    files = set(git(args.repository, "ls-tree", "-r", "--name-only", args.revision).stdout.splitlines())
    if not files:
        raise SystemExit("no files in this revision")
    named = set(re.findall(r"tests\.\w+\.hep_ml\.\w+", content(args.repository, args.revision, ".github/workflows/tests.yml")
                           + content(args.repository, args.revision, PLUGIN + "tools/optional_modules.json")))
    missing = sorted(m for m in named if PLUGIN + m.replace(".", "/") + ".py" not in files)
    open_places = {t: [p for p in places if p.split(":")[0] not in KNOWN] for t, places in found.items()}
    report = {"revision": git(args.repository, "rev-parse", args.revision).stdout.strip(), "places": {t: len(p) for t, p in found.items()},
              "open": {t: p for t, p in open_places.items() if p}, "waiting": sorted({p for v in found.values() for p in v if p.split(":")[0] in KNOWN}),
              "backend_modules": len(named), "backend_modules_missing": missing, "registered_scripts": len(registered(args.repository, args.revision))}
    ok = not report["open"] and not missing and bool(named)
    if args.before:
        earlier, present = registered(args.repository, args.before), registered(args.repository, args.revision)
        report["before"] = {"registered_scripts": len(earlier), "gone": sorted(earlier - present), "added": sorted(present - earlier)}
        ok = ok and {p.rsplit("/", 1)[1].removesuffix(".py") for p in earlier - present} == set(TOOLS) and not present - earlier
    print(json.dumps({"ok": ok, **report}, indent=1))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

"""Compares train_bdt.py with its parent byte for byte, apart from the fields and files that lane C2 declares. SYNTHETIC data.

Usage: compare_with_parent.py PARENT CHANGED REPORT.json [--jobs N] [--only TEXT]   (options of compare_outputs.py of lane S2)

The cases are those of lanes/s2/compare_outputs.py. From the JSON documents of both programs the declared parts are taken out; what
is left must be equal as text. A document of the parent must survive this unchanged, otherwise the comparison itself fails.
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "s2"))
import compare_outputs  # noqa: E402

SUMMARY_FIELDS = ("id_column", "rounds_per_fold", "training_sample_kind", "missing_rates", "domain_models", "domain_not_modelled")
DEFAULT_KEYS = ("domain_events", "domain_max_patterns")
MODEL_FILE = re.compile(r"domain_model_\d+\.json")
plain_differences = compare_outputs.differences


def without_declared(where, content):
    if where == "file run_summary.json":
        document = json.loads(content)
        for name in SUMMARY_FIELDS:
            document.pop(name, None)
        return json.dumps(document, indent=1, allow_nan=False).encode()
    if where == "stdout" and content.startswith(b"{"):
        document = json.loads(content)
        document.pop("domain_check", None)
        if "defaults_used" in document:
            document["defaults_used"] = [k for k in document["defaults_used"] if k not in DEFAULT_KEYS]
        if "files_of_an_earlier_run" in document:
            document["files_of_an_earlier_run"] = [f for f in document["files_of_an_earlier_run"] if not MODEL_FILE.fullmatch(f)]
            document["reason"] = re.sub(MODEL_FILE.pattern + ", ", "", document["reason"])
        return json.dumps(document, indent=1).encode() + b"\n"
    if where == "artifact" and content.startswith(b"{"):
        document = json.loads(content)
        document["outputs"] = [o for o in document["outputs"] if not o["kind"].startswith("domain-model:")]
        for source in document["extension"]["source_files"]:
            if source["role"] == "run-summary":
                source["sha256"] = "of the summary"
        return json.dumps(document, indent=1).encode()
    return content


def declared_differences(first, second):
    kept = [{k: without_declared(k, v) for k, v in side.items() if not MODEL_FILE.search(k)} for side in (first, second)]
    for name in ("file run_summary.json", "stdout"):
        if first.get(name, b"").startswith(b"{") and kept[0][name] != first[name]:
            return [{"where": name, "first": "the parent already has a declared field, or is written in another form", "second": ""}]
    return plain_differences(*kept)


if __name__ == "__main__":
    compare_outputs.differences = declared_differences
    sys.exit(compare_outputs.main())

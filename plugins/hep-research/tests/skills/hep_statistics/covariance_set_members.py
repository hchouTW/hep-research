"""The committed covariance set of build_covariance.py rebuilt in PARTS parts, one per module
test_build_covariance_members_*.py (slow tier; about an hour in all on one core, nearly all of it in the 60 `series` members, 10 to
115 s each)."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPT = PLUGIN / "skills" / "hep-statistics" / "scripts" / "build_covariance.py"
ASSETS = PLUGIN / "skills" / "hep-statistics" / "assets" / "crflux-covariance"
RECORDS = PLUGIN / "profiles" / "experiments" / "ams-02" / "datasets"
READY = os.environ.get("HEP_SLOW_TESTS") == "1" and RECORDS.is_dir()
REASON = "slow (a ninth of the covariance set, about 8 minutes; needs the AMS-02 profile): set HEP_SLOW_TESTS=1"
PARTS = 9


def members(part):
    """The ids of one part: every PARTS-th of the list sorted by kind, which spreads the slow `series` members evenly."""
    sys.path.insert(0, str(SCRIPT.parent))
    import build_covariance
    manifest = json.loads((ASSETS / "manifest.json").read_text(encoding="utf-8"))
    listed = sorted((m["kind"], m["id"]) for m in build_covariance.expand_manifest(manifest))
    return sorted(name for _, name in listed[part - 1::PARTS])


def check_part(case, part):
    """The members rebuild to their fingerprints, pass, and keep the time-independent parts out of the matrix."""
    wanted = members(part)
    with tempfile.TemporaryDirectory() as folder:
        done = subprocess.run([sys.executable, "-B", str(SCRIPT), "set", "--manifest", str(ASSETS / "manifest.json"),
                               "--records-dir", str(RECORDS), "--out", folder, "--members", ",".join(wanted),
                               "--fingerprints", str(ASSETS / "fingerprints.json")],
                              capture_output=True, text=True, timeout=7200)
        case.assertEqual(done.returncode, 0, done.stdout[-3000:] + done.stderr[-3000:])
        summary = json.loads((Path(folder) / "summary.json").read_text(encoding="utf-8"))
    case.assertEqual(sorted(summary["members"]), wanted)
    for name, row in summary["members"].items():
        with case.subTest(member=name):
            case.assertTrue(row["passed"] or row.get("excluded"))
            if row["kind"] in ("series", "series-nuisances"):
                case.assertNotIn("time_independent", row["in_matrix"])
                case.assertIn("time_independent", row["not_in_matrix"])

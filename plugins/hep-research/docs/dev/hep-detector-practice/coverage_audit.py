"""Recompute the counts of coverage-audit.md and resolve its anchors. Run: python3 coverage_audit.py"""
import collections
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
REFS = ROOT / 'skills' / 'hep-detector' / 'references'
sys.path.insert(0, str(ROOT))
from tests.skills.hep_detector.test_reference_links import anchors  # noqa: E402  (the repository's slug rule)


def main() -> int:
    counts, broken, package, rows = {}, [], None, {}
    for line in (HERE / 'coverage-audit.md').read_text(encoding='utf-8').splitlines():
        if line.startswith('## '):
            package = line[3:].strip()
        row = re.match(r'\| ([A-Z]{2}\d+) \| ([CPM]) \| ([^|]*) \|', line)
        if not row:
            continue
        counts.setdefault(package, collections.Counter())[row.group(2)] += 1
        rows.setdefault(package, []).append(row.group(1))
        for target in re.findall(r'`([^`]+)`', row.group(3)):
            name, _, anchor = target.partition('#')
            path = REFS / name
            if not path.is_file() or (anchor and anchor not in anchors(path)):
                broken.append(f'{row.group(1)}: {target}')
    audited = [name for package, names in rows.items() if package != 'After writing' for name in names]
    if rows.get('After writing') != audited or counts['After writing']['C'] != len(audited):
        broken.append('After writing: rows differ from the audited ones, or a row is not covered')
    print(json.dumps({'counts': {k: {m: v[m] for m in 'CPM'} for k, v in counts.items()}, 'broken': broken}))
    return 1 if broken or not counts else 0


if __name__ == '__main__':
    sys.exit(main())

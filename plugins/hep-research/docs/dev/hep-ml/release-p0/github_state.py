"""Read the JSON answers of gh for the release steps, from standard input.
Usage: github_state.py pull-request | pr-checks NAMES | main-checks NAMES     (NAMES: the required ones, separated by |)"""
import json
import sys


def pull_request(rows):
    """One line: state, number, head and merge commit; '-' for what does not exist."""
    rows = [r for r in rows if not r["isCrossRepository"]]
    live = [r for r in rows if r["state"] in ("OPEN", "MERGED")]
    if len(live) > 1:
        sys.exit(f"more than one pull request of this branch: {[r['number'] for r in live]}")
    if not live:
        if rows:
            sys.exit(f"the pull request {rows[0]['number']} of this branch was closed without a merge; open it again on GitHub if that was a mistake")
        return "NONE - - -"
    r = live[0]
    return f"{r['state']} {r['number']} {r['headRefOid']} {(r['mergeCommit'] or {}).get('oid', '-')}"


def checks(rows, required):
    """'pass', 'wait', 'fail' or 'unreadable', with the reason. rows: (name, state) with state pass, wait or fail."""
    failed = sorted({name for name, state in rows if state == "fail"})
    if failed:
        return f"fail: {', '.join(failed)}"
    absent = [name for name in required if name not in {name for name, _ in rows}]
    if absent:
        return f"wait: not started yet: {', '.join(absent)}"
    open_ones = [name for name, state in rows if state == "wait"]
    if open_ones:
        return f"wait: {len(open_ones)} of {len(rows)} not finished"
    skipped = [name for name in required if (name, "pass") not in rows]
    return f"fail: required but skipped: {', '.join(skipped)}" if skipped else f"pass: {len(rows)} checks"


def main():
    text, kind = sys.stdin.read(), sys.argv[1]
    if kind == "pull-request":
        print(pull_request(json.loads(text)))
        return
    if "no checks reported" in text:
        print("wait: no checks reported yet")
        return
    try:
        answer = json.loads(text)
        if kind == "pr-checks":
            rows = [(r["name"], {"pass": "pass", "skipping": "skip", "pending": "wait"}.get(r["bucket"], "fail")) for r in answer]
        else:
            rows = [(r["workflowName"], "wait" if r["status"] != "completed" else {"success": "pass", "skipped": "skip"}.get(r["conclusion"], "fail"))
                    for r in answer]
    except (ValueError, KeyError, TypeError):
        print(f"unreadable: {text.strip()[:200]!r}")
        return
    print(checks(rows, sys.argv[2].split("|")))


if __name__ == "__main__":
    main()

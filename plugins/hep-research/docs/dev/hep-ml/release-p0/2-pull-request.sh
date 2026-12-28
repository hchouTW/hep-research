#!/bin/bash
# Step 2, only the author: push the branch and open the pull request.   2-pull-request.sh CHECKOUT
set -euo pipefail
# shellcheck source=common.sh
. "$(dirname "$0")/common.sh"
[ "${COMMON_COMPLETE:-}" = yes ] || { echo "STOPPED: common.sh is not complete. Copy the scripts again" >&2; exit 1; }
start "$@"
need_python
tip=$(hash_of "refs/heads/$BRANCH") || stop "there is no branch $BRANCH here"
need_only_signatures "$tip"
ledger=$(git show "$tip:$LEDGER") || stop "the ledger cannot be read"
python3 "$HERE/sign.py" /dev/stdin --status <<< "$ledger"
find_pr "$BRANCH"
if [ "$PR_STATE" = MERGED ]; then
  [ "$PR_HEAD" = "$tip" ] || stranded "the branch here is at $tip"
  need_decisions "$tip" || stranded "decisions are missing in it"
fi
push_and_open "$BRANCH" "$tip" "$MAIN_EXPECTED" "$PR_TITLE" "$PR_BODY" need_ready

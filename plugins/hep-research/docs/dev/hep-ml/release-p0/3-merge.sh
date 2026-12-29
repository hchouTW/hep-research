#!/bin/bash
# Step 3, only the author: wait for the checks of the pull request, then merge it with a merge commit.   3-merge.sh CHECKOUT
set -euo pipefail
# shellcheck source=common.sh
. "$(dirname "$0")/common.sh"
[ "${COMMON_COMPLETE:-}" = yes ] || { echo "STOPPED: common.sh is not complete. Copy the scripts again" >&2; exit 1; }
start "$@"
need_python
tip=$(hash_of "refs/heads/$BRANCH") || stop "there is no branch $BRANCH here"
need_only_signatures "$tip"
find_pr "$BRANCH"
if [ "$PR_STATE" = MERGED ]; then
  [ "$PR_HEAD" = "$tip" ] || stranded "the branch here is at $tip"
  need_decisions "$tip" || stranded "decisions are missing in it"
fi
merge_pr "$BRANCH" "$tip" "$MAIN_EXPECTED" need_ready

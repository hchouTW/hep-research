#!/bin/bash
# Step 6, only the author: wait for the checks of the release pull request, then merge it.   6-release-merge.sh CHECKOUT
set -euo pipefail
# shellcheck source=common.sh
. "$(dirname "$0")/common.sh"
[ "${COMMON_COMPLETE:-}" = yes ] || { echo "STOPPED: common.sh is not complete. Copy the scripts again" >&2; exit 1; }
start "$@"
need_python
find_first_merge
tip=$(hash_of "refs/heads/$RELEASE_BRANCH") || stop "there is no branch $RELEASE_BRANCH here. Run step 4"
need_release_commit "$tip" "$FIRST_MERGE"
merge_pr "$RELEASE_BRANCH" "$tip" "$FIRST_MERGE" need_no_tag

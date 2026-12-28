#!/bin/bash
# Step 5, only the author: push the release branch and open its pull request.   5-release-pull-request.sh CHECKOUT
set -euo pipefail
# shellcheck source=common.sh
. "$(dirname "$0")/common.sh"
[ "${COMMON_COMPLETE:-}" = yes ] || { echo "STOPPED: common.sh is not complete. Copy the scripts again" >&2; exit 1; }
start "$@"
need_python
find_first_merge
tip=$(hash_of "refs/heads/$RELEASE_BRANCH") || stop "there is no branch $RELEASE_BRANCH here. Run step 4"
need_release_commit "$tip" "$FIRST_MERGE"
push_and_open "$RELEASE_BRANCH" "$tip" "$FIRST_MERGE" "$RELEASE_TITLE" "$RELEASE_BODY" need_no_tag

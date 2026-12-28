#!/bin/bash
# Step 4, local only: make the three commits of the release and the local branch for them.   4-release-commit.sh CHECKOUT SECTION
# SECTION: your copy of release-check.md with every FILL replaced; it becomes the release check in VALIDATION.md.
# Everything is made in a separate checkout; the branch appears at the end or not at all.
set -euo pipefail
# shellcheck source=common.sh
. "$(dirname "$0")/common.sh"
[ "${COMMON_COMPLETE:-}" = yes ] || { echo "STOPPED: common.sh is not complete. Copy the scripts again" >&2; exit 1; }
start "$@"
need_python
find_first_merge
tip=$(look_up "refs/heads/$RELEASE_BRANCH") || stop "the branches cannot be read"
if [ -n "$tip" ]; then
  need_release_commit "$tip" "$FIRST_MERGE"
  say "$RELEASE_BRANCH exists already at $tip. Nothing to do."
  exit 0
fi
[ $# = 2 ] || stop "the second argument is your copy of release-check.md"
case $2 in /*) ;; *) stop "give the full path of $2" ;; esac
section=$(cat -- "$2") || stop "$2 cannot be read"
case $section in *FILL*) stop "$2 still has a FILL" ;; esac
case $section in "## {VERSION} release check "*) ;; *) stop "$2 must start with the heading of release-check.md" ;; esac
need_main "$FIRST_MERGE"
need_decisions "$FIRST_MERGE" || stranded "decisions are missing in it"
wait_until_green main "$FIRST_MERGE"
need_main "$FIRST_MERGE"
scratch_tree "$FIRST_MERGE"
make_release "$FIRST_MERGE" "$FIRST_PR" "$2"
tip=$RELEASE_TIP
git -C "$REPO" branch --no-track "$RELEASE_BRANCH" "$tip" || stop "the branch $RELEASE_BRANCH was not made"
say "Done: $RELEASE_BRANCH is at $tip, only here. Read it:  git log -p $FIRST_MERGE..$RELEASE_BRANCH -- ':!*/release-manifests/*'"

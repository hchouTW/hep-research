#!/bin/bash
# Step 7, only the author: tag the merge commit of the release, by its hash, when its checks on main passed.   7-tag.sh CHECKOUT
set -euo pipefail
# shellcheck source=common.sh
. "$(dirname "$0")/common.sh"
[ "${COMMON_COMPLETE:-}" = yes ] || { echo "STOPPED: common.sh is not complete. Copy the scripts again" >&2; exit 1; }
start "$@"
need_python
find_first_merge
tip=$(hash_of "refs/heads/$RELEASE_BRANCH") || stop "there is no branch $RELEASE_BRANCH here"
need_release_commit "$tip" "$FIRST_MERGE"
find_pr "$RELEASE_BRANCH"
[ "$PR_STATE" = MERGED ] || stop "the pull request of $RELEASE_BRANCH is not merged. Run step 6"
merge=$PR_MERGE
need_merge_commit "$merge" "$FIRST_MERGE" "$tip"
git merge-base --is-ancestor "$merge" refs/remotes/origin/main || stop "$merge is not on origin/main"
[ "$(version_at "$merge")" = "$VERSION" ] || stop "$merge does not have the version $VERSION"
here=$(look_up "refs/tags/$TAG") || stop "the tags cannot be read"
[ -z "$here" ] || here=$(hash_of "$here") || stop "the tag $TAG cannot be read"
[ -z "$here" ] || [ "$here" = "$merge" ] || stop "the tag $TAG exists here at $here, not at $merge"
[ -z "$here" ] || [ "$(git cat-file -t "refs/tags/$TAG")" = tag ] || stop "the tag $TAG here is not an annotated tag"
there=$(remote_hash "refs/tags/$TAG") || stop "GitHub cannot be read"
if [ -n "$there" ]; then
  there=$(remote_hash "refs/tags/$TAG^{}") || stop "GitHub cannot be read"
  [ "$there" = "$merge" ] || stop "the tag $TAG on GitHub is at ${there:-no annotated commit}, not at $merge"
  say "$TAG is on GitHub at $merge already. Nothing to do."
  exit 0
fi
wait_until_green main "$merge"
say "This step will tag $merge as $TAG and push the tag. This publishes the release."
confirm "tag $VERSION"
[ -n "$here" ] || git tag -a "$TAG" -m "hep-research $VERSION" "$merge" || stop "git tag failed"
git push origin "refs/tags/$TAG" || stop "the tag was not pushed. Start this step again"
there=$(remote_hash "refs/tags/$TAG^{}") || stop "GitHub cannot be read"
[ "$there" = "$merge" ] || stop "the tag on GitHub is at ${there:-nothing}, not at $merge"
say "Done: $TAG is on GitHub at $merge."

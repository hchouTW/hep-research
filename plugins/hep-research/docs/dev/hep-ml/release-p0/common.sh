# shellcheck shell=bash
# Functions of the steps 1 to 7. Each step does: . common.sh; start "$@"
set -euo pipefail
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
# shellcheck source=settings.sh
. "$HERE/settings.sh"
[ "${SETTINGS_COMPLETE:-}" = yes ] || { echo "STOPPED: settings.sh is not complete. Copy the scripts again" >&2; exit 1; }
FILES=13   # the lines of files.sha256: every file except itself and settings.sh
PLUGIN=plugins/hep-research
LEDGER=$PLUGIN/docs/evidence/sci-fixes.json
TREE=""

say() { printf '%s\n' "$*"; }
stop() { printf 'STOPPED: %s\nNothing after this point was done.\n' "$*" >&2; exit 1; }

cleanup() {
  if [ -n "$TREE" ]; then
    cd "$REPO"
    git -C "$REPO" worktree remove --force "$TREE/tree" >/dev/null 2>&1 || true
    rm -rf -- "$TREE"
  fi
}

start() {  # start REPO: the checkout in which the step works
  [ "$(grep -c . "$HERE/files.sha256")" = "$FILES" ] && (cd "$HERE" && sha256sum --check --strict --quiet files.sha256) \
    || stop "the scripts in $HERE are not complete, or were changed. Copy them again"
  [ $# -ge 1 ] || stop "the first argument is the folder of the checkout"
  REPO=$(git -C "$1" rev-parse --show-toplevel) || stop "$1 is no Git checkout"
  [ -d "$REPO/$PLUGIN" ] || stop "$REPO has no $PLUGIN"
  cd "$REPO"
  trap cleanup EXIT
  trap 'exit 130' INT TERM HUP
}

confirm() {  # confirm WORD: the person types the word; anything else stops
  [ -t 0 ] || stop "this step asks a person for a confirmation and needs a terminal"
  local answer=""
  printf 'Type  %s  to go on, anything else to stop: ' "$1"
  read -r answer || true
  [ "$answer" = "$1" ] || stop "not confirmed"
}

need_python() {
  python3 -c 'import sys, numpy; sys.exit(sys.version_info < (3, 13))' || stop "python3 must be 3.13 or later, with NumPy"
}

need_clean() {
  local changed
  changed=$(git status --porcelain --untracked-files=no) || stop "git status failed"
  [ -z "$changed" ] || stop "the checkout has uncommitted changes"
}

hash_of() { git rev-parse -q --verify "$1^{commit}"; }

look_up() { git for-each-ref --format="%(objectname)" "$1"; }  # look_up FULL_REF: empty when it does not exist; an error only when Git fails

need_main() {  # need_main HASH: origin/main, freshly fetched, is this commit
  local now
  git fetch -q --no-tags origin || stop "git fetch failed"
  now=$(hash_of refs/remotes/origin/main) || stop "origin/main is not known"
  [ "$now" = "$1" ] || stop "origin/main is $now, expected $1. Someone else merged. Before step 3: merge main into the branch, check it again, then set the new hashes in settings.sh. After step 3: the fixes are in main, but the release must be prepared again from the new main; ask the agent"
}

scratch_tree() {  # scratch_tree COMMIT: a separate checkout in $TREE/tree; the checkout of the user is not touched
  TREE=$(mktemp -d)
  git worktree add -q --detach "$TREE/tree" "$1" || stop "no separate checkout of $1"
}

need_only_signatures() {  # need_only_signatures COMMIT: HEAD_EXPECTED plus signatures in the ledger, nothing else
  local files folder
  git merge-base --is-ancestor "$HEAD_EXPECTED" "$1" || stop "$1 does not contain the reviewed commit $HEAD_EXPECTED"
  files=$(git diff --name-only "$HEAD_EXPECTED" "$1") || stop "git diff failed"
  [ -z "$files" ] || [ "$files" = "$LEDGER" ] || stop "after the reviewed commit more than the ledger changed: $files"
  folder=$(mktemp -d)
  git show "$HEAD_EXPECTED:$LEDGER" > "$folder/reviewed.json" && git show "$1:$LEDGER" > "$folder/now.json" \
    && python3 "$HERE/sign.py" "$folder/now.json" --only-signatures-since "$folder/reviewed.json" \
    || { rm -rf -- "$folder"; stop "the ledger changed in more than the signatures"; }
  rm -rf -- "$folder"
}

remote_hash() {  # remote_hash REF: its hash on GitHub, empty when it does not exist
  local lines
  lines=$(git ls-remote origin "$1") || return 1
  printf '%s' "${lines%%[[:space:]]*}"
}

find_pr() {  # find_pr BRANCH: PR_NUMBER, PR_STATE (NONE, OPEN or MERGED), PR_HEAD, PR_MERGE
  local answer
  answer=$(gh pr list --head "$1" --base main --state all --limit 100 --json number,state,headRefOid,mergeCommit,isCrossRepository) \
    || stop "gh pr list failed"
  answer=$(python3 "$HERE/github_state.py" pull-request <<< "$answer") || stop "the pull request of $1 is not usable"
  read -r PR_STATE PR_NUMBER PR_HEAD PR_MERGE <<< "$answer"
}

stranded() {  # stranded REASON: something is missing on main although the pull request is merged
  stop "pull request $PR_NUMBER of $BRANCH is merged already, at $PR_HEAD, and $1. A new commit on this branch cannot reach main any more. Way out: the paragraph 'Decided too late' in part 4 of the sign-off pack"
}

need_decisions() {  # need_decisions COMMIT: the S1 entries are signed and the waiver is decided in its ledger
  local ledger
  ledger=$(git show "$1:$LEDGER") || stop "the ledger cannot be read"
  python3 "$HERE/sign.py" /dev/stdin --need-release <<< "$ledger"
}

need_no_tag() {
  local here there
  here=$(look_up "refs/tags/$TAG") || stop "the tags cannot be read"
  there=$(remote_hash "refs/tags/$TAG") || stop "GitHub cannot be read"
  [ -z "$here$there" ] || stop "the tag $TAG exists already (here: ${here:-no}, on GitHub: ${there:-no}), so step 7 could not make it. Find out whose it is, or take another VERSION in settings.sh"
}

need_free_release() {  # nothing has the names that the steps 4 to 7 will use
  local here there state
  need_no_tag
  here=$(look_up "refs/heads/$RELEASE_BRANCH") || stop "the branches cannot be read"
  there=$(remote_hash "refs/heads/$RELEASE_BRANCH") || stop "GitHub cannot be read"
  [ -z "$here$there" ] || stop "the branch $RELEASE_BRANCH exists already (here: ${here:-no}, on GitHub: ${there:-no}), so steps 4 and 5 could not make it. Find out whose it is, or take another VERSION in settings.sh"
  state=$(find_pr "$RELEASE_BRANCH"; printf '%s' "$PR_STATE") || exit 1
  [ "$state" = NONE ] || stop "there is a pull request of $RELEASE_BRANCH already"
}

need_ready() {  # need_ready COMMIT: before the P0 push and merge, everything that steps 4 to 7 need and that can be known now
  git merge-base --is-ancestor "$MAIN_EXPECTED" "$1" || stop "$1 does not contain main at $MAIN_EXPECTED"
  need_decisions "$1" || stop "steps 4 to 7 need these decisions, and after the merge they come too late"
  need_free_release
  say "Rehearsal: the release commits of step 4 are made in a separate checkout and thrown away."
  scratch_tree "$1"
  sed 's/FILL.*/(rehearsal)/' "$HERE/release-check.md" > "$TREE/section.md"
  make_release "$1" 0 "$TREE/section.md"
  cd "$REPO"
  git worktree remove --force "$TREE/tree" || stop "the separate checkout of the rehearsal could not be removed"
  rm -rf -- "$TREE"
  TREE=""
  say "The rehearsal passed."
}

make_release() {  # make_release BASE PULL_REQUEST SECTION: the three release commits on BASE in $TREE/tree; sets RELEASE_TIP
  local day edits check
  day=$(date -u +%F)
  cd "$TREE/tree/$PLUGIN"
  python3 "$HERE/release_edits.py" "$VERSION" "$day" "$2" || stop "release_edits.py failed"
  python3 -m unittest tests.tools.test_scifix_ledger tests.tools.test_scifix_schemas tests.tools.test_scifix_advisories || stop "the ledger tests failed"
  python3 tools/scifix_advisories.py check > "$TREE/advisories" || stop "the advisories are not valid: $(head -c 2000 "$TREE/advisories")"
  git commit -q -a -m "release: hep-research $VERSION" || stop "git commit failed"
  edits=$(git rev-parse --short=8 HEAD)
  python3 "$HERE/add_section.py" VALIDATION.md "$3" "VERSION=$VERSION" "DAY=$day" "PR=$2" "MERGE=${1:0:8}" "EDITS=$edits" \
    || stop "the release check was not added"
  git commit -q -m "VALIDATION: $VERSION release check" -- VALIDATION.md || stop "git commit failed"
  mkdir "$TREE/export"
  (cd "$TREE/tree" && git archive "HEAD:$PLUGIN") | tar -x -C "$TREE/export" || stop "git archive failed"
  python3 tools/release_manifest.py generate --root "$TREE/export" --out "release-manifests/$VERSION.json" || stop "no manifest"
  python3 tools/release_manifest.py verify --root "$TREE/export" --manifest "release-manifests/$VERSION.json" > "$TREE/verify" || stop "the manifest is not right"
  git add "release-manifests/$VERSION.json"
  git commit -q -m "chore: release manifest $VERSION" || stop "git commit failed"
  for check in check_packaging.py check_retired_names.py "skill_scripts.py --check" "reference_inventory.py --check"; do
    # shellcheck disable=SC2086
    python3 tools/$check > "$TREE/check" || stop "$check failed: $(tail -c 2000 "$TREE/check")"
  done
  RELEASE_TIP=$(hash_of HEAD)
  need_release_commit "$RELEASE_TIP" "$1"
}

push_and_open() {  # push_and_open BRANCH COMMIT MAIN TITLE BODY CHECK: CHECK COMMIT must pass before the push
  local there i
  find_pr "$1"
  if [ "$PR_STATE" = MERGED ]; then
    [ "$PR_HEAD" = "$2" ] || stop "pull request $PR_NUMBER of $1 is merged at $PR_HEAD, but $1 here is at $2"
    say "Pull request $PR_NUMBER of $1 is already merged. Nothing to do."
    return
  fi
  if [ "$PR_STATE" = OPEN ] && [ "$PR_HEAD" = "$2" ]; then say "Pull request $PR_NUMBER of $1 is open at $2. Nothing to do."; return; fi
  need_main "$3"
  "$6" "$2"
  there=$(remote_hash "refs/heads/$1") || stop "GitHub cannot be read"
  say "This step will" "  - push $2 to the branch $1 on GitHub$([ "$there" != "$2" ] || echo ' (already there)')"
  [ "$PR_STATE" = OPEN ] && say "  - which updates pull request $PR_NUMBER" || say "  - open a pull request to main: $4"
  confirm push
  if [ "$there" != "$2" ]; then
    git push origin "$2:refs/heads/$1" || stop "the push failed"
    there=$(remote_hash "refs/heads/$1") || stop "GitHub cannot be read"
    [ "$there" = "$2" ] || stop "$1 on GitHub is ${there:-absent}, not $2"
  fi
  if [ "$PR_STATE" = NONE ]; then
    gh pr create --head "$1" --base main --title "$4" --body "$5" || stop "the pull request was not opened"
  fi
  for i in 1 2 3 4 5 6; do
    find_pr "$1"
    if [ "$PR_STATE" = OPEN ] && [ "$PR_HEAD" = "$2" ]; then say "Pull request $PR_NUMBER is open at $2."; return; fi
    [ "$i" = 6 ] || sleep "$((POLL_SECONDS < 10 ? POLL_SECONDS : 10))"
  done
  stop "GitHub does not show an open pull request of $1 at $2"
}

wait_until_green() {  # wait_until_green KIND NAME: KIND pr (NAME its number) or main (NAME the commit)
  local deadline answer verdict bad=0 needed
  deadline=$(( $(date +%s) + WAIT_MINUTES * 60 ))
  if [ "$1" = pr ]; then needed=$PR_CHECKS; else needed=$MAIN_WORKFLOWS; fi
  while :; do
    # gh ends with an error while no check exists yet, so its text and not its exit code is read
    if [ "$1" = pr ]; then answer=$(gh pr checks "$2" --json name,bucket 2>&1) || true
    else answer=$(gh run list --branch main --event push --commit "$2" --limit 100 --json workflowName,status,conclusion 2>&1) || true; fi
    verdict=$(python3 "$HERE/github_state.py" "$1-checks" "$needed" <<< "$answer") || stop "the state of the checks cannot be read"
    say "$(date +%T) $verdict"
    case $verdict in
      pass*) return ;;
      wait*) bad=0 ;;
      unreadable*) bad=$((bad + 1)); [ "$bad" -lt 5 ] || stop "GitHub gave no usable answer five times" ;;
      *) stop "not all checks passed. Look at them on GitHub; after a rerun start this step again" ;;
    esac
    [ "$(date +%s)" -lt "$deadline" ] || stop "the checks did not finish in $WAIT_MINUTES minutes. Start this step again later"
    sleep "$POLL_SECONDS"
  done
}

need_merge_commit() {  # need_merge_commit MERGE MAIN HEAD: a merge commit of these two parents
  local parents
  parents=$(git rev-parse "$1^@" | tr '\n' ' ') || stop "$1 is not known"
  [ "$parents" = "$2 $3 " ] || stop "$1 is not the merge commit of $2 and $3 (parents: $parents)"
}

merge_pr() {  # merge_pr BRANCH COMMIT MAIN CHECK: CHECK COMMIT must pass before the merge; sets PR_MERGE
  find_pr "$1"
  [ "$PR_STATE" != NONE ] || stop "there is no pull request of $1. Run the step before"
  [ "$PR_HEAD" = "$2" ] || stop "pull request $PR_NUMBER is at $PR_HEAD, but $1 here is at $2"
  if [ "$PR_STATE" = MERGED ]; then
    git fetch -q --no-tags origin || stop "git fetch failed"
    need_merge_commit "$PR_MERGE" "$3" "$2"
    say "Pull request $PR_NUMBER is already merged as $PR_MERGE. Nothing to do."
    return
  fi
  need_main "$3"
  "$4" "$2"
  wait_until_green pr "$PR_NUMBER"
  need_main "$3"
  need_no_tag
  say "This step will merge pull request $PR_NUMBER ($1 at $2) into main at $3, with a merge commit."
  confirm "merge $PR_NUMBER"
  need_main "$3"
  gh pr merge "$PR_NUMBER" --merge --match-head-commit "$2" || stop "GitHub refused the merge, or its answer was lost. Start this step again: it looks first"
  find_pr "$1"
  [ "$PR_STATE" = MERGED ] || stop "pull request $PR_NUMBER is not merged"
  git fetch -q --no-tags origin || stop "merged as $PR_MERGE, but git fetch failed"
  need_merge_commit "$PR_MERGE" "$3" "$2"
  say "Merged as $PR_MERGE."
}

find_first_merge() {  # the merge of the P0 pull request: FIRST_PR, FIRST_MERGE
  find_pr "$BRANCH"
  [ "$PR_STATE" = MERGED ] || stop "the pull request of $BRANCH is not merged"
  git fetch -q --no-tags origin || stop "git fetch failed"
  need_merge_commit "$PR_MERGE" "$MAIN_EXPECTED" "$PR_HEAD"
  need_only_signatures "$PR_HEAD"
  FIRST_PR=$PR_NUMBER FIRST_MERGE=$PR_MERGE
}

version_at() {
  local text
  text=$(git show "$1:$PLUGIN/.claude-plugin/plugin.json") || return 1
  python3 -c 'import json, sys; print(json.load(sys.stdin)["version"])' <<< "$text"
}

need_release_commit() {  # need_release_commit COMMIT BASE: the three commits of step 4 on BASE
  git merge-base --is-ancestor "$2" "$1" || stop "$1 does not start from the merge $2"
  [ "$(git rev-list --count "$2..$1")" = 3 ] || stop "$1 is not the three commits of step 4"
  [ "$(version_at "$1")" = "$VERSION" ] || stop "$1 does not have the version $VERSION"
  git cat-file -e "$1:$PLUGIN/release-manifests/$VERSION.json" || stop "$1 has no manifest of $VERSION"
}

COMMON_COMPLETE=yes

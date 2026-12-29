#!/bin/bash
# Step 1, only the author: sign ledger entries. It signs what is named, and nothing without a name.
#   1-sign.sh CHECKOUT                                            show what is signed
#   1-sign.sh CHECKOUT LOGIN BDT-WEIGHT-SCALE BDT-ASIMOV-TIED-SCORES   the proposed call: the two S1 entries
#   1-sign.sh CHECKOUT LOGIN ALL                                  a separate choice: all eight entries
#   1-sign.sh CHECKOUT --waiver                                   a separate choice: BDT-EVENT-KEY-FORM needs no advisory
# Runs the ledger tests on the signed ledger in a separate checkout, and only then adds one commit to the branch here.
set -euo pipefail
# shellcheck source=common.sh
. "$(dirname "$0")/common.sh"
[ "${COMMON_COMPLETE:-}" = yes ] || { echo "STOPPED: common.sh is not complete. Copy the scripts again" >&2; exit 1; }
start "$@"
shift
need_python
[ "$(git symbolic-ref -q --short HEAD || true)" = "$BRANCH" ] || stop "the checkout is not on the branch $BRANCH"
need_clean
tip=$(hash_of HEAD)
need_only_signatures "$tip"
say "Now, at $tip:"
python3 "$HERE/sign.py" "$LEDGER" --status
if [ $# = 0 ]; then say "Nothing named, nothing signed."; exit 0; fi
find_pr "$BRANCH"
if [ "$PR_STATE" = MERGED ]; then
  [ "$PR_HEAD" = "$tip" ] || stranded "the branch here is at $tip"
fi
day=$(date -u +%F)
if [ "$1" = --waiver ]; then
  [ $# = 1 ] || stop "--waiver takes no names"
  task=(--waiver "$day") word=waive what="decide that BDT-EVENT-KEY-FORM needs no advisory" subject="Decision of the maintainer: no advisory for BDT-EVENT-KEY-FORM"
else
  [ $# -ge 2 ] || stop "name the entries to sign, or ALL"
  task=(--sign "$1" "$day" "${@:2}") word=sign what="sign as maintainer ($1): ${*:2}" subject="Sign-off of the maintainer: ${*:2}"
fi
scratch_tree "$tip"
cd "$TREE/tree"
python3 "$HERE/sign.py" "$LEDGER" "${task[@]}" || stop "sign.py failed"
changed=$(git diff --name-only) || stop "git diff failed"
if [ -z "$changed" ]; then say "Already done. Nothing to do."; exit 0; fi
[ "$PR_STATE" != MERGED ] || stranded "this decision is not in it"
say "This step will $what, and add this as one commit to the local branch $BRANCH:"
python3 "$HERE/sign.py" "$LEDGER" --status
confirm "$word"
(cd "$PLUGIN" && python3 -m unittest tests.tools.test_scifix_ledger tests.tools.test_scifix_schemas tests.tools.test_scifix_advisories) || stop "the ledger tests failed; the branch is as before"
git commit -q -m "$subject" -- "$LEDGER" || stop "git commit failed; the branch is as before"
new=$(hash_of HEAD)
need_only_signatures "$new"
git -C "$REPO" merge -q --ff-only "$new" || stop "the branch could not take the commit $new"
say "Done: $BRANCH is at $new. Nothing is on GitHub yet."

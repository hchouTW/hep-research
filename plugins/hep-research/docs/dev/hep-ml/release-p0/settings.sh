# shellcheck shell=bash disable=SC2034
# What the steps expect. Change a value here only after a new check of the branch.
MAIN_EXPECTED=ce382dc5a2f91e80ebd4df797961c4d4458474d9     # origin/main for which the sign-off pack was made (release 0.93.0)
HEAD_EXPECTED=4802c24b5353d0b33c293fb7a81f22173ea3b2db     # the reviewed head of the branch; only signatures may follow it
BRANCH=sci-fix/hep-ml-p0-release
VERSION=0.94.0
RELEASE_BRANCH=release/$VERSION
TAG=hep-research--v$VERSION
PR_TITLE="hep-ml: weights and Asimov cuts of the BDT, domain-shift report, model comparison"
PR_BODY="Two S1 and four S2 corrections and two input checks in three hep-ml scripts. Advisories SFA-2026-135 to -139.

Merge with a merge commit, not squash and not rebase: the ledger names commits by hash.

🤖 Generated with [Claude Code](https://claude.com/claude-code)"
RELEASE_TITLE="Release $VERSION"
RELEASE_BODY="Release $VERSION. Merge with a merge commit.

🤖 Generated with [Claude Code](https://claude.com/claude-code)"
# names as GitHub shows them, separated by |: checks that must exist and pass on a pull request; any other check that fails stops the merge too
PR_CHECKS="checks-complete|guard|lint|stats-backends|bdt-backend|torch-backend|simreco|published releases unchanged|pdg-cross-check"
# workflows that must exist and pass on main after a merge; any other one that fails stops the next step too
MAIN_WORKFLOWS="tests|guard"
POLL_SECONDS=${POLL_SECONDS:-60}
WAIT_MINUTES=${WAIT_MINUTES:-300}
SETTINGS_COMPLETE=yes   # the last line: a copy that was cut short does not have it

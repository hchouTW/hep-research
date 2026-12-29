"""Shared script statuses, exit codes and their mapping to artifact status labels (F-04). Standard library only.

Two vocabularies meet in a script's output and are kept apart:
- the run status, the JSON "status" key: what happened to this run. Its exit code is fixed by the hep-computing
  script contract (skills/hep-computing/SKILL.md): 0 ok, 1 negative verdict, 2 bad input, 3 missing dependency or
  incomplete. No other exit code is used;
- the artifact status label (contracts/vocab/core.json artifact_statuses): what the inputs and results are
  (synthetic, observed, ...). A script takes it with --status (default unvalidated) and echoes it as "status_label".
  Some older detector and measurement scripts echo the label under "status" (the measurement ones are marked 'json'
  in CASES of tests/skills/hep_measurement/test_cli_contract.py; the hep-detector ones are recorded in VALIDATION.md,
  T17 decisions).
The obligation states of the rule registry (satisfied, violated, not_applicable, unverified, unsupported) are a third
vocabulary and are not mapped here.

"refused" means a negative verdict (exit 1): the tool ran its checks and refuses the input or the result (a plan, a
covariance, a response that fails its validation). Input a tool cannot read or use is "rejected" (exit 2). One
documented exception keeps its own exit code: the protected-use guard (core/protected/guard.py protected_main) and the
permit check (contracts/permit.py) refuse a run before it starts with "status": "refused" and exit 3, because the run
does not happen (no result, nothing written; docs/protected-data-architecture.md,
skills/hep-computing/references/engineering-playbook.md). Some older tools also print "refused" with exit 2 for some
input they cannot use and say so in their usage text (contracts/comparison/gate.py, core/evidence/query.py,
contracts/migrate_statistical_result.py, the partition campaign CLI, skills/hep-ml/assets/inference.py); new code uses
"rejected" for that.

Usage in a script:
    from core.status import add_status_argument, exit_code
    add_status_argument(parser)                 # --status LABEL, default unvalidated
    print(json.dumps({"status": "ok", "status_label": args.status, ...}))
    return exit_code("ok")
"""
from __future__ import annotations

import sys

EXIT_OK, EXIT_NEGATIVE, EXIT_BAD_INPUT, EXIT_INCOMPLETE = 0, 1, 2, 3
EXIT_CODES = (EXIT_OK, EXIT_NEGATIVE, EXIT_BAD_INPUT, EXIT_INCOMPLETE)

# run status -> exit code. The first name in each group is the preferred one for new scripts; the others are in use
# in shipped scripts and keep their meaning.
RUN_STATUSES = {
    "ok": EXIT_OK, "passed": EXIT_OK, "pass": EXIT_OK, "written": EXIT_OK, "converged": EXIT_OK,
    "failed": EXIT_NEGATIVE, "fail": EXIT_NEGATIVE, "refused": EXIT_NEGATIVE, "not-converged": EXIT_NEGATIVE,
    "invalid": EXIT_NEGATIVE, "rerun-required": EXIT_NEGATIVE,
    "rejected": EXIT_BAD_INPUT, "error": EXIT_BAD_INPUT,
    "incomplete": EXIT_INCOMPLETE, "missing-dependency": EXIT_INCOMPLETE, "not-run": EXIT_INCOMPLETE,
}

# contracts/vocab/core.json artifact_statuses (tests/core/test_status.py keeps the two equal; core does not read contracts)
ARTIFACT_LABELS = ("failed", "unvalidated", "preliminary", "synthetic", "asimov", "observed", "user-supplied",
                   "validated-in-scope", "projection", "outside-validated-range", "optimization-biased",
                   "component-unclosed", "illustrative", "provisional")
DEFAULT_LABEL = "unvalidated"

# what a run status does to the labels of an artifact written from the run. None: no artifact may be written (the
# input was refused or the run did not happen); otherwise the label added to the input labels.
_ADDED_LABEL = {EXIT_OK: "", EXIT_NEGATIVE: "failed", EXIT_INCOMPLETE: "unvalidated"}
_NO_ARTIFACT = frozenset({"rejected", "error", "refused", "missing-dependency", "not-run"})


def exit_code(status: str) -> int:
    """The exit code of a run status. An unknown status is a programming error in the calling script; it is named on
    stderr and gives exit 3 (incomplete: the run's outcome cannot be classified). It never gives 1, which reads as a
    negative verdict, as the uncaught KeyError did, and never 0 or 2, which would read as ok or as the user's input."""
    try:
        return RUN_STATUSES[status]
    except (KeyError, TypeError):
        print(f"core.status: unknown run status {status!r} (a programming error in this script); exit "
              f"{EXIT_INCOMPLETE}, incomplete. Known statuses: {', '.join(RUN_STATUSES)}", file=sys.stderr)
        return EXIT_INCOMPLETE


def artifact_labels(status: str, labels: list[str] | tuple[str, ...] = (DEFAULT_LABEL,)) -> list[str] | None:
    """Labels for an artifact written from a run with this status: the input labels, plus 'failed' after a negative
    verdict or 'unvalidated' after an incomplete run; None when no artifact may be written. An unknown status is a
    ValueError: an artifact is never labelled from a run whose outcome is not known."""
    if not isinstance(status, str) or status not in RUN_STATUSES:
        raise ValueError(f"unknown run status {status!r}; known: {list(RUN_STATUSES)}")
    code = exit_code(status)
    if status in _NO_ARTIFACT:
        return None
    bad = [x for x in labels if x not in ARTIFACT_LABELS]
    if bad:
        raise ValueError(f"unknown artifact status label(s) {bad}; known: {list(ARTIFACT_LABELS)}")
    out = list(dict.fromkeys(labels))
    added = _ADDED_LABEL[code]
    if added and added not in out:
        out.append(added)
    return out


def add_status_argument(parser, default: str = DEFAULT_LABEL, help_text: str | None = None) -> None:
    """--status LABEL: the artifact status label of the inputs, echoed as "status_label" (default unvalidated)."""
    parser.add_argument("--status", choices=ARTIFACT_LABELS, default=default,
                        help=help_text or f"status label of the inputs, echoed as status_label (default {default})")

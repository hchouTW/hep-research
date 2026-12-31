# Hand-over: lane `state`

Branch `technical-reports/state`; the commit that adds this file. Standard library only, Python 3.13, Linux (it uses `flock`).

## Files

| File | Content |
|---|---|
| `evals/technical-report/state/state.py` | command line, state file, lock, attempts, resume, `STATE.md` |
| `evals/technical-report/state/gates.py` | when a gate may open without the maintainer |
| `evals/technical-report/state/graph.json` | the graph of `execution.md`, section 10, and the tasks left out per level |
| `evals/technical-report/state/tests/test_state.py` | tests, in temporary folders only |

## Move from the hand-kept file

`S="<python3.13> evals/technical-report/state/state.py --work <work folder>"`. The work folder holds `charter.json`, `state.json` and `lead.lock/`.

```bash
mv <work folder>/state.json <work folder>/state-by-hand.json
rm -r <work folder>/lead.lock          # only your own lock, made by hand
$S lock take --owner lead-1
$S init --from <work folder>/state-by-hand.json --owner lead-1
$S gate G0 --answer yes --words "<answer in approvals.md>" --date 2026-12-31 --owner lead-1
$S resume                              # lists the running tasks
$S settle rules --as running --limit-hours 8 --owner lead-1      # and so on for each running task
```

The import does not take over a gate as open, because the hand-kept file does not hold the maintainer's words. A task imported without a digest is listed under `no_digest`. Unknown fields are kept under `imported`.

## Daily use

```bash
$S next                                                          # what may start now, gates, questions, tasks over their limit
$S start notes --limit-hours 4 --jobs "<agent, job name or job list>" --owner lead-1
$S finish notes --check "<test>" --exit 0 --commit <sha> --repo <clone> --owner lead-1    # or --path FILE, repeatable
$S fail notes --cause "<text>" --owner lead-1                    # --ask "<question>" stops at once with a question
$S fail pilot --cause "<text>" --technical node-loss --cost-usd 3 --owner lead-1
$S retry notes --words "<maintainer's answer>" --owner lead-1    # one more attempt for a blocked task
$S gate G2 --answer yes --words "<answer>" --cap-usd 300 --owner lead-1
$S gate G2 --automatic --evidence evidence.json --owner lead-1
$S progress --owner lead-1
$S summary --out plugins/hep-research/docs/dev/technical-reports/STATE.md --owner lead-1
$S lock release --owner lead-1
```

Later session: `lock take`, or `lock replace --words "<maintainer's word>"`; then `resume`, `settle` or `finish` or `fail` for each task in `settle_first`, then `next`. Nothing starts before that. `settle --as` takes `running` (its job or agent still works), `restarted` (a lane agent goes on from its last commit; same attempt, new clock; not for paid tasks) and `not-started` (nothing was started; the attempt is given back).

Exit codes: 0 ok; 1 refused, or a failure was recorded or found; 2 bad input; 3 stop: settle first, or ask the maintainer.

`evidence.json`: `{"conditions": {"<id>": true}, "spent_usd": 0, "reserved_usd": 0, "projected_usd": 0}`. The ids are in `gates.CONDITIONS`; the amounts are needed for G2 (all remaining Phase A runs, without the factor 1.5) and G4 (live routing run). The amounts should come from the runner's cost record.

## Tests

`PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s evals/technical-report/state/tests -t evals/technical-report/state`

37 tests pass, in 3 to 41 seconds on a login node, depending on its load (most of the time is disk access). They cover the three levels to the end, automatic mode to the end, a real SIGKILL before and after every step that changes the disk, a second lead, the questions of automatic mode, resume and the import. Eight deliberate faults put into copies of the code, one at a time, were each found by at least one test. An import of a copy of the real hand-kept file also worked.

## Lines for shared files

`.github/workflows/tests.yml`, after the behavioral-harness step:

```yaml
      - name: Technical-report state tool tests (no model calls)
        if: matrix.part.key == 'static' && steps.sel.outputs.run == 'true'
        working-directory: .
        run: python -m unittest discover -s evals/technical-report/state/tests -t evals/technical-report/state
```

The first test compares `graph.json` with section 10 of `docs/dev/technical-reports/execution.md`; it fails if one of them changes alone.

## Where the specification left a choice

- **Time limits**: no values are given, so `start` demands `--limit-hours`. A result recorded after the limit counts as failed, unless `--ended` gives an earlier end. The lead must take that time from a record, such as the commit time or `end.json`.
- **Success**: the tool does not run the check. The lead names it and gives its exit code; any other code than 0 records a failure.
- **Paid tasks**: the graph has one task for a whole set of runs. The tool allows it two attempts, the second only after a technical cause of section 4. Attempts, reservations and costs of single sessions belong to the runner. Lost single sessions should therefore be repeated inside the running task, not by failing it.
- **Caps**: a paid task starts only with a cap that is not used up: the cap named in the gate's answer, for that gate's runs only, otherwise the charter's. The answer to G1, G2 or G4 is refused if neither exists.
- **G1 in automatic mode**: "fix the cause within the loop limits" is counted as three tries; the third miss asks. An incomplete charter or a passed end date asks at once.
- **After a question or a "no"**, only the maintainer's answer opens that gate.
- **Automatic charter with an empty field**: every gate asks, as in `stepwise`. With a level below `full`, automatic opening is refused.
- **Refused paid runs**: `level-none` works only after a "no" at G1 or G2. The charter stays as it is; the level in force is in the state file.
- **`retry --words`** is not named in the specification. Without it a blocked task could go on only by editing the file by hand.
- **`end_date`** itself is still allowed (UTC). Running tasks may finish after it.

## Open points

- A new charter, for example with a later end date, cannot replace the first one: the tool refuses a changed `charter.json`. If the maintainer grants one, a rule for it is needed.
- After a "no" at G3 nothing more starts. The way out in `TASK.md` (the fix of the thousands separator alone, and a report) is not in the graph.
- `resume` reports a changed result but `start` does not check digests again; run `resume` at every start of a session.
- `level-none` and `waive-routing` have no way back.
- The kill tests stop the process with SIGKILL; a power failure or a fault of the shared storage was not tested. The lock was tested on one host, not between two login nodes.

# E0 — evaluation infrastructure of the paper-quality task

Code and tests for the two held-out evaluations E-W (writing quality) and E-R (manuscript-review detection); TASK
§6.1. Repository root only, never shipped. Standard library plus numpy/scipy (simulation and the t interval). Every
command prints one JSON object with `status`; exit codes 0 ok, 1 findings or failure, 2 bad or missing input,
3 incomplete. No command prints output content: runners print status, sha256 digests and cost.

| Item | File | What it does |
|---|---|---|
| shared | `e0/sandbox.py` | plugin snapshot (`git archive <commit>:plugins/hep-research`), bwrap bind layout, environment allowlist, credential, self-test |
| shared | `e0/session.py` | one session: fresh run folders, self-test, `claude -p` (prompt on stdin), move everything to the destination, delete the run folder, digests |
| shared | `e0/stream.py` | facts from the stream-json: init (model, CLI version, plugins), references read, plugin scripts run, figures opened, cost, turns, errors |
| 1 | `run_answers.py` | E-W answer runner; `plan` writes the interleaved pairing order |
| 2 | `run_trials.py` | E-R trial runner: Agent tool allowed, own hep-review store on node-local disk at `/store`, export and verify-export after the session |
| 2 | `er2_plan.py` | the run plan of E-R2: both arms, the round arm A sits out, launch order; held-out plans run with `--network api-only` only |
| 2 | `author_build.py`, `custody.sh` | the whole case build of E-R2 and E-S2 as stages that go on after a stop; the user's own steps (build, sheets, encrypt, open) |
| 2 | `launch_trials.py`, `launch_step.py`, `steps.sh` | reviews as one Slurm array in the plan's order; one model step as a job; batches spread, merged and rerun |
| 2 | `check_run.py` | before grading: every review against the committed digest list and the commit, prompt and model of its arm; the plan and commitment files; the base cards |
| 2 | `freeze.py` | digests of the frozen files (`FREEZE.sha256` in both evaluation folders) and their check |
| R6 | `crosscheck.py`, `prompts/problem-grouper.md` | E-R2 checks of the materiality judgements: burden with one judgement per problem, blind sheets for the user |
| 3 | `seal.py` | manifest, salted commitments (`tools/commit_gold.py`, nonces into `private/_nonces/`), verification (`tools/verify_gold.py`), encryption commands for the user |
| 4 | `slurm.py` | job scripts in `$WR/slurm/<step>/job-<k>.sh`, afterok chains, start/end JSON, status |
| 5 | `e0/session.py`, `e0/sandbox.py` | fresh `CLAUDE_CONFIG_DIR`/`CODEX_HOME`, HOME and TMPDIR per run; CLI state moved to the run's destination |
| 6 | `ceiling_check.py`, `prompts/ceiling-grader.md` | blind ceiling check: baseline runs, two graders (forward and reversed item order), scoring |
| 7 | `normalise.py`, `markers.json` | normalised outputs for graders and blind pair files with a separate label key |
| 8 | `convert_integrity.py` → `integrity-items.json` | I1–I3 (`rc-eval-04`, `-05`, `-08`) as W0 items |
| 9 | `author_mode.py` | the case author (Codex or the fallback Claude author) sandboxed in `AUTHOR/` |
| 10 | `permutation.py`, `simulate.py` | patched permutation tool (exact Fractions, leave-one-case-out, max-T, sign test, interval); pre-freeze simulation and the E-R bootstrap coverage check |
| R3 | `grade_outputs.py`, `prompts/ew-grader.md`, `e0/panel.py` | E-W grader runner for T10: g1/g2 (forward, reversed), optional Codex x1, third grader g3 on splits, one replacement per uncalibrated grader; `score` applies the majority rule and writes the `permutation.py` decision form `{"quality", "nr", "critical"}` plus a report |
| R3 | `adjudicate.py`, `prompts/er-adjudicator.md` | E-R adjudication (matching planted defects, valid-unplanted/rejected on unmatched findings and controls) and the scorer: D with its studentized bootstrap interval, G3 pooled rate, majority detection (Clopper-Pearson), precision, primary false-alarm rate, G3 literal rate, valid-unplanted on controls, undetermined rate, success rates, by sub-brief and tag, `result.json` |
| R3 | `blind_pairs.py` | the frozen seeded blind-pair draw (8 or 12 distinct eligible cases, seeded round), then `normalise.py pairs`; seed and draw recorded |
| R3 | `make_integrity_cases.py` → `integrity-cases/` | I1–I3 as E0 case folders (`/case`, `/out/answer.md`), tied to `integrity-items.json` by `integrity-cases/index.json` (outside the case folders); `check` compares byte for byte |
| R3 | `recount.py` | recomputes the heuristic reachability facts of finished runs from `stream.jsonl` |
| 11 | `tests/` | unittest tests on synthetic data, with a fake `claude` CLI in real bwrap |

## Sandbox

Every held-out session runs in `bwrap` from an empty root (reimplemented from the holdout harness, not imported):

| Inside | Source | Mode |
|---|---|---|
| `/usr /lib /lib64 /bin /sbin /etc` | host (symlinks recreated as symlinks); `/etc/slurm` masked by an empty tmpfs where it exists | ro |
| interpreter prefix, at its written path | the interpreter (`python3` on PATH for the plugin's scripts) | ro |
| `/opt/cli/` | the folder of the resolved CLI binary (never HOME as a whole) | ro |
| `/plugin/hep-research` | the snapshot of one commit | ro |
| `/case` | one case folder | ro |
| `/out` | fresh per-run folder; the cwd; deliverables only | rw |
| `/state/config`, `/state/home`, `/tmp` | fresh per-run `CLAUDE_CONFIG_DIR` (= `CODEX_HOME`), HOME and TMPDIR | rw |
| `/store` (E-R), `/author` (author mode, graders: ro) | per command | |

`--unshare-pid --die-with-parent --new-session`, own `/proc` and `/dev`; the network is shared (the CLI needs it).
The environment is built from nothing: PATH, HOME, LANG, TERM, TZ, TMPDIR, CLAUDE_CONFIG_DIR, CODEX_HOME,
DISABLE_AUTOUPDATER, PWD, the credential and `HEP_REVIEW_HOST_PROFILE` (E-R only); a value naming WR, the main
checkout, a worktree, the cases root or the outputs folder is refused. The prompt goes to the CLI on stdin, so host
`ps` never shows case text.

**Self-test**, before every session, on host paths and inside the very sandbox the session gets: no bind source
contains a forbidden root (WR, main checkout, worktrees, HOME, `~/.claude`, `~/.codex`, `/ceph` and its real
spelling, munge and Slurm folders, the cases root, the outputs folder, other cases, `private/`, AUTHOR for baseline
runs, `--protect` paths); inside, none of those paths exists (where one leads to a same-path bind, its other entries
along the way are checked instead); at most 8 PIDs in `/proc`; `sbatch --test-only` fails; the bound plugin tree
equals the archive's file list and holds no `docs/dev/` and no `tests/skills/hep_authoring|hep_citations|hep_review`;
`/out`, config, HOME, TMPDIR (and masked folders) are empty at start; `/case` and the snapshot are not writable.
The case folder must be a real folder holding no symlink and no hard-linked file, and no bind may resolve through
a symlink into a forbidden root. A failure means no session; the run folder records `infra-evidence.json`
(TASK §6.6). Init check while streaming: other plugins loaded, or hep-research not loaded from the snapshot, stops
the session before the first model turn.

**Failures, signals, retries.** Whatever ends a run (normal end, exception, SIGTERM/SIGINT; Slurm jobs get SIGTERM
120 s before their limit), the run folder is moved into the destination with a record, never deleted unmoved.
Infrastructure evidence (retryable once, then `blocked`; §3.2) is only a failure before the first model turn:
credential blocked, self-test failed, isolation stop at init, no init event, an explicit authentication error
(401/403, expired OAuth token, invalid key) before any model turn, a kill before the first turn. A run whose model
session started and then failed, timed out or was killed (`killed`, `runner-error`) counts as it is and is never
repeated. Two endings after the first turn are interruptions, rerun once with two attempts in all: a usage limit before the report is whole, a stop
from outside; with `--rerun-no-response` of `run_trials.py run` and `stats_review.py run` (E-R2, E-S1, E-S2) also a session that ends because the API gave no response,
whatever it had written. An export error after an E-R session is recorded (`after_error`), the trial's outputs are kept. A
destination without a record is reported and the plan goes on. Run folders left by a SIGKILL (owner process gone)
make the runners refuse to start until `--sweep` moves each beside its destination as `<dest>.stale-<hex>` and
writes the destination's record (`killed`; infrastructure evidence only if no model turn happened).

**Fresh state (item 5).** Each run gets new config, HOME and TMPDIR folders on node-local disk; after the session they
move into `<dest>/cli-state/` and the run folder is deleted. A later run's sandbox never binds an earlier run's
destination (the outputs folder is forbidden), so it cannot read its transcript (test
`test_later_run_cannot_see_earlier_transcript`).

**Credential.** At the launch of each session the runner, outside bwrap, reads `~/.claude/.credentials.json` and takes
only `claudeAiOauth.accessToken` and `claudeAiOauth.expiresAt`; the token goes into the session environment as
`CLAUDE_CODE_OAUTH_TOKEN`. The refresh token is never passed or stored, the file is never copied or bound, the token
is never printed or logged. A token expiring before `max(--min-token-minutes, --wall-s/60 + 15)` minutes from now
blocks the run before the session (`status: blocked`, infrastructure evidence). After each run the destination is
scanned for the token (raw and base64); any copy is replaced by `[REDACTED-CREDENTIAL]` and flagged
(`token_leak: true` and the files) in the record. `--credential api-key` uses `$WR/secrets/anthropic-api-key`
(mode 600) as `ANTHROPIC_API_KEY` instead. `--credential token-file` uses `$WR/secrets/claude-token`
(mode 600, from `claude setup-token`) as `CLAUDE_CODE_OAUTH_TOKEN`. The session cannot refresh the token, so it cannot rotate the user's login.

## Case folder and outputs

```
<cases_root>/<case_id>/case.json   {"id", "prompt", "max_turns"? (30), "budget_usd"?, "kind"? ("answer"|"review"),
                                    "keep_plan"? (normaliser: plan files kept for graders)}
<cases_root>/<case_id>/...         input files; the prompt names them /case/<file> and asks for files under /out
plan.json (E-W)                    {"plan": [{"case", "version": "baseline"|"candidate", "round"}, ...]}  in order
plan.json (E-R)                    {"plan": [{"case", "trial"}, ...]}
<outputs>/<case>__<version>__r<round>/   (E-R: <case>__trial<n>/)
    out/                deliverables      stream.jsonl, stderr.txt      selftest.json
    cli-state/{config,home,tmp}           record.json (facts, digests of infra files and prompt, status)
    infra-evidence.json (only for a failure before the first model turn) DIGESTS (sha256sum format)
    store-export.json, store-export.log (E-R)
<outputs>/<run>.infra-<n>/, <run>.stale-<hex>/   discarded attempts, kept as evidence; the normaliser never uses them
<outputs>/_costs.jsonl              total_cost_usd per run; the running sum enforces --budget-cap-usd

AUTHOR/<evaluation>/public/<case>/...             case folders (format above)
AUTHOR/<evaluation>/private/<case>/items.json     {"items": [{"id", "dimension", "text", "replacement"?}],
                                                   "assigned_dimensions"?}
AUTHOR/<evaluation>/private/calibration/          calibration items and outputs graders read
                                                   (items.json {"items": [...], "runs": [labels]} + output folders)
AUTHOR/<evaluation>/private/calibration-key/expected.json   {"grades": [{"item", "run", "held"}]}, masked from graders
AUTHOR/<evaluation>/private/_author-cli-state/<session>/    author mode's CLI state and stream (sealed with private/)
AUTHOR/<evaluation>/private/ceiling/{runs,graders}/, items-status.json, shares.json
```

Sealing: `seal.py commands` refuses (exit 1) while AUTHOR holds anything outside `public/` and `private/` of an
evaluation, and prints an archive check (file count per archive) to run before the `rm`.

The run digest printed is the sha256 of `DIGESTS`; per-file digests are printed without names. A run with a record is
never repeated; a run that ended on infrastructure evidence before the session is kept as `<name>.infra-<n>` and may
be retried once (§3.2), then `blocked`. Per-run `--max-budget-usd` comes from `budget_usd`, else `--budget-usd`.

## How to run (examples; paths as on this host)

```bash
PY=/path/to/python3.13; I=evals/research_communication/authoring-items/infra; WR=~/.local/state/hep-research/paper-quality
$PY $I/run_answers.py plan --cases c1,c2 --rounds 3 --seed 11 --out plan.json
$PY $I/run_answers.py run --plan plan.json --cases-root $WR/sealed/quality/public --outputs $WR/sealed/quality/outputs \
    --repo . --model <model> --baseline-commit <BASE> --candidate-commit <FINAL_HEAD> --budget-cap-usd 40
$PY $I/run_trials.py run --plan trials.json --cases-root $WR/sealed/review/public --outputs $WR/sealed/review/outputs \
    --repo . --commit <head> --model <model> --prompt <coordinator.md> --host-profile <id>
$PY $I/ceiling_check.py baseline|grade|score --author-eval /var/tmp/author/quality ...  # user, pinned node
$PY $I/seal.py manifest|commit|verify|commands /var/tmp/author/quality ...             # user, H1(b2)
$PY $I/seal.py check-calibration /var/tmp/author/quality   # also run by `commands`: refuses calibration material
                                                            # that states the masked verdicts
$PY $I/author_mode.py start --author /var/tmp/author --evaluation quality --brief brief.md --codex-key-file <file>
$PY $I/run_trials.py plan --cases-file instances.json --trials 3 --seed 5 --out trials.json
$PY $I/normalise.py graders|pairs ...; $PY $I/simulate.py ew|er ...
$PY $I/grade_outputs.py grade --graders-in $WR/sealed/quality/graders-in --cases-root $WR/sealed/quality/public \
    --private $WR/sealed/quality/private --grades $WR/sealed/quality/grades --key-dir $WR/sealed/quality/private-key \
    --protect $WR/sealed/quality/outputs --model <model> [--codex --codex-key-file <file>]   # then --third if needed
$PY $I/grade_outputs.py score ... --out quality/result-data.json
# estimation mode (drop rule not applied): pass --no-drop-rule to both grade_outputs.py grade and score
$PY $I/adjudicate.py grade|score --outputs $WR/sealed/review/outputs --private $WR/sealed/review/private ...
$PY $I/blind_pairs.py draw --eligible blind-eligible.json --remaining remaining.json --seed <S> --out pairs.json \
    [--outputs ... --cases-root ... --pairs-out $WR/sealed/quality/pairs --key-dir $WR/sealed/quality/private-key]
$PY $I/recount.py --runs <outputs folder> --out recount.json
$PY $I/permutation.py --data d.json   # with {"quality", "nr", "critical"}: the §6.7 rules 1-3 decision (`decide`)
$PY $I/slurm.py plan --step T10 --jobs jobs.json --chain; $PY $I/slurm.py submit --dry-run $WR/slurm/T10
```

Common sandbox options: `--wr`, `--bwrap`, `--claude-bin`, `--interp-prefix` (default: the running interpreter),
`--work-root` (node-local, default `/var/tmp/pq-e0-<uid>`, kept at mode 0700), `--protect PATH`, `--wall-s`,
`--credential`, `--credentials-file`, `--min-token-minutes`, `--sweep`. `slurm.py plan` resolves `--claude-bin` and
adds `--interp-prefix` to runner commands at plan time (`--export=NONE` leaves a minimal PATH) and refuses jobs whose
`sessions × wall_s` does not fit the time limit.

## Tests

```bash
cd "$WT" && python3 -m unittest discover -s evals/research_communication/authoring-items/infra/tests \
    -t evals/research_communication/authoring-items/infra
```

(Python ≥ 3.13 with numpy and scipy.) The bwrap tests skip where bwrap cannot start. No test calls a model.

## Fixes after paper-quality T10

The T10 run (tools frozen at T4) needed three wrappers (deviations D-18 to D-20 in
`plugins/hep-research/docs/dev/paper-quality/STATE.md`); the tools now do it themselves:
- `grade_outputs.py grade --third` also runs g3 when g1 and g2 split on a critical-failure kind (`score` needed it).
- `e0/panel.key_entries` reads the E-R key form `{"grades": [{"item", "run", "verdict"}]}` by item; a grader's
  verdict under a suffix name (`F1` for `cal-F1`) counts when exactly one unanswered key name ends in it.
- `grade_outputs.py --no-drop-rule` (estimation mode) grades and scores the kept items of cases marked dropped.
- `adjudicate.py score` reads the kernel's tier from the report text ("target Rn, achieved Rm") when no structured
  field holds it.
- `seal.py commands` refuses while calibration material graders read states the expected verdicts
  (`--allow-calibration-disclosure` overrides; `seal.py check-calibration` runs the check alone).
Tests: `tests/test_followups.py`.

## Limitations

- **Open network from sandboxed Bash.** The CLI needs the network, so Bash inside the sandbox has it too.
- **The access token is readable inside the sandbox** (environment of the session and its Bash). It is short-lived
  and cannot be refreshed there; it is revoked after T10.
- **Advisory custody parts**: that the developer context does not open the decrypted public part before the reveal or
  the ceiling-check outputs cannot be enforced on a shared filesystem.
- The init check compares plugin paths with `/plugin/hep-research`; if the CLI reports a cached copy path instead, the
  T2 dry run shows it and the check needs adjusting.
- Ceiling graders calibrate in the same session before grading (prompt step 1); `score` compares their verdicts
  with the masked key and lets a grader below `--calibration-min` (default all correct) decide nothing.
- **Token lifetime.** The session cannot refresh its access token. If the user's own interactive CLI refreshes its
  login during a run, the server may invalidate the token in flight (unverified); the run then fails as it is.
- **What the sandbox reveals.** `/proc/self/mountinfo` shows bind sources: run folders and E-R stores have opaque
  names, but the case path (`.../sealed/<evaluation>/public/<case>`) and the snapshot path (`.../snapshots/<commit>/`)
  are visible, so a session can tell it is in an evaluation; it cannot tell the arm from the run folder.
- **E-R export on the host.** `review.py export` and `verify-export` run after the session from the snapshot, on the
  host, with a 600 s timeout, no shell and a minimal environment, on a store the model wrote; they are the plugin's
  own code.
- **Localhost.** The network namespace is shared, so sandboxed Bash can reach services listening on the host's
  localhost; prefer compute nodes, where few user services listen.
- **Reachability facts are heuristic** and decide nothing: Read/Grep/Glob inputs, and Bash text split into simple
  commands with the working directory tracked per agent across `cd` (and across Bash calls, start `/out`); file
  arguments of readers (cat, sed, head, tail, less, grep, awk, ...) and `open('...')` literals in `python3 -c` are
  resolved; references (`skills/*/references/`) and `SKILL.md` reads are counted separately. Variables, globs,
  command substitution, subshell-local `cd` and what scripts read internally are not seen.
- **Graders (T10).** The grader runners bind one case's normalised outputs (or staged trials), its inputs, its gold
  folder, the calibration material and a host-staged items file read-only; the calibration key, the grader key
  (`--key-dir`), the raw outputs (`--protect` them for E-W), other cases and the rest of `private/` are forbidden
  roots. Calibration verdicts are compared on the host. A finding listed by a minority of adjudicators is treated as
  not a finding; three-way splits with Codex go to g3 and are `unresolved` if g3 sides with none.
- Author mode with Codex records the exit code only (Codex output is not Claude stream-json).
- The pair normaliser removes only marker spans (and lines that are wholly a shell command); a draft losing more
  than 2 % of its words is listed for manual review (exit 1). Residual version cues in grader outputs are counted
  per output in the grader key.
- HOME inside the sandbox is `/state/home`, not `/out`, so stray dotfiles never mix with deliverables.

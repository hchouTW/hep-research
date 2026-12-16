# E0 engineering review (T2, fresh-context reviewer)

Date: 2026-12-07. Reviewer: a fresh-context session that did not write E0. Scope: the untracked folder
`WT/evals/research_communication/authoring-items/infra/`, reviewed against TASK.md §2.2, §2.5, §3.2–§3.3, §6.1 items
1–11, §6.2, §6.5–§6.8, plus the user's design change: the access token alone, read at launch and passed as
`CLAUDE_CODE_OAUTH_TOKEN`. No repository file was modified. No model was called and no Slurm job was submitted.

Paths below are relative to `infra/`. Throwaway probes are in
`(session scratchpad)/e0-review/`: `sb_probe.py`, `sym_probe.py`, `norm_probe.py`,
`perm_probe.py` and `er_probe.py`.

## What was checked and holds

- **Test suite.** 33 tests, all pass (py313, 36 s).
- **Sandbox binds, probed in real bwrap with the real layout** (WR from env.sh, interpreter under `/ceph/work`, a
  snapshot of the WT HEAD):
  - The self-test passes and checks 257 absent paths.
  - The root holds only bin, case, ceph/work/... (down to the interpreter prefix), dev, etc, lib*, out, plugin, proc,
    sbin, state, tmp and usr.
  - Nothing of HOME, WR, `~/.claude`, MAIN or the worktrees is visible. Of `/ceph`, only the interpreter path is
    visible. `/proc` shows 2 PIDs and `/proc/1/root` is the sandbox root.
  - Only fds 0–2 are inherited. `/dev/shm` is private and empty.
  - The environment holds exactly the 11 allowlisted variables.
  - `munge.key` is unreadable. `/run` is absent. `sbatch --test-only` fails: the configless DNS SRV lookup and munge
    are both unavailable.
  - The alternative spelling `/ceph/work` vs `/ceph/sharedfs/work` is covered, because `/ceph` is a root and its
    entries are walked.
- **CLI state freshness.** Each run gets new config, HOME and TMPDIR folders, checked empty inside the sandbox. They
  are moved to `<dest>/cli-state` afterwards, and the outputs root is never bound. A later run cannot read an earlier
  transcript. There is a test for this.
- **Credential.** Only `accessToken` and `expiresAt` are taken. The refresh token is never passed. The token appears
  in no record and is not printed (tested). It goes to the session only through the environment, never on argv.
- **Statistics (permutation.py).**
  - The convolution p-value equals the brute force over all 32,000 relabellings exactly (26001/32000).
  - The Monte Carlo max-T p-values agree with an exact enumeration (0.487/0.320/0.993 vs 0.480/0.315/0.992).
  - The sign test is exact. Fractions are scaled to integers by the lcm, so ties cannot split.
- **Retry/blocked bookkeeping.**
  - Two attempts are allowed after infrastructure evidence recorded before the session; the next invocation returns
    `blocked`.
  - Any run with a non-infrastructure record is never repeated.
  - Graders can never change gold: AUTHOR is bound read-only and earlier graders' folders are masked.
  - Nonces go into `private/_nonces` before encryption.

## Findings

### C1 (critical): the normaliser grades a discarded infrastructure attempt instead of the valid rerun
- **Where:** `normalise.py:44-51` (`runs_by_key`); interacts with `e0/cli.py:373-386` (`<dest>.infra-<n>`) and
  `e0/session.py:111` (facts stored on every post-session record).
- **What is wrong:** `outputs.glob("*/record.json")` also picks up `<rid>.infra-1/record.json`. The filter keeps any
  record that has `facts`, which includes `isolation-stop` and `infra-failure` (auth error before the first turn, or
  no init). The dict key is (case, version, round). `Path` sorting puts `rid` before `rid.infra-1`, so the discarded
  attempt overwrites the valid run.
- **Failure scenario:** a candidate run hits "authentication error before the first model turn" and is resubmitted
  (§6.6 allows this). Graders and the blind pair file then get the empty, discarded attempt. The candidate scores
  zero on that output, with no warning. `norm_probe.py` reproduces this: "picked for candidate r1:
  c1__candidate__r1.infra-1".
- **Fix:**
  - Skip any folder whose name matches `\.infra-\d+$` and any record with `infra_evidence: true`.
  - Fail with exit 3 if two folders map to the same (case, version, round).
  - Add a test.

### C2 (critical): the author's CLI state (a plaintext transcript of all gold) survives sealing
- **Where:** `author_mode.py:315,337` (dest `AUTHOR/.cli-state/<rid>`) vs `seal.py:106-130` (`commands` tars and
  `rm -rf`s only `AUTHOR/<evaluation>`); the docstring at `author_mode.py:9-10` claims the opposite.
- **What is wrong:** author mode moves `stream.jsonl`, `stderr.txt` and the fresh `CLAUDE_CONFIG_DIR`/`CODEX_HOME`
  (Codex `sessions/*.jsonl`) into `AUTHOR/.cli-state/`. `--author-eval` is `AUTHOR/<evaluation>`, so the encryption
  and delete commands never touch `AUTHOR/.cli-state`.
- **Failure scenario:** the user follows the printed commands exactly. Every case, gold answer and defect list stays
  in plaintext on the pinned node (or in `WR/author/.cli-state` in the fallback), readable by the developer context.
  This breaks §2.2 ("No plaintext gold or nonce stays on the host after sealing") and §6.1 item 9 ("encrypted and
  deleted with it").
- **Fix:** do one of the following:
  - write author CLI state under `AUTHOR/<evaluation>/private/_author-cli-state/`, masked inside author mode as now;
  - or have `seal.py commands` take AUTHOR and archive `.cli-state` into the private archive.

  Either way, have `seal.py commands` end with a check that lists any remaining file under AUTHOR and refuses to
  print `rm` until the archives list cleanly. Add a test that seals and asserts nothing is left.

### M1 (major): a killed or crashed session leaves transcripts (and gold) on disk, and halts the plan
- **Where:** `e0/session.py:129-131` (`except BaseException: rmtree(rd)`), no SIGTERM handler anywhere;
  `run_answers.py:89-92`, `run_trials.py:247-250` (`partial`, then `break`); `run_trials.py:206-210` (uncaught
  `TimeoutExpired` from the export); `slurm.py:239` (default time 02:00:00) vs `--wall-s 3600` per session.
- **What is wrong:**
  1. When Slurm kills a job at its time limit (SIGTERM, then SIGKILL), Python runs no cleanup. The run folder
     `$TMP_LOCAL/pq-e0-$USER/run-<case>__<version>__r<n>-*/` stays with `side/stream.jsonl`, `config/`, `out/`. For
     author, ceiling and grader sessions that is plaintext gold outside AUTHOR, never cleaned.
  2. Any exception after the session (for example `export_store` exceeding 600 s) deletes the run folder: the outputs
     and transcript of a started trial are destroyed. `dest` is left without `record.json`.
  3. A destination without a record is `partial`, and the runner `break`s. Every later run of the plan is stalled
     until someone edits the plan or uses `--start`.
  4. An exception before the session (for example `session_env` refusing a value) also leaves an empty destination,
     which is then unretryable.
- **Failure scenario:** a T10 job with `--count 3` and a 2 h limit is killed during the third session. The plan stops
  there for every later job, and the transcript sits on the node's `/var/tmp`.
- **Fix:**
  - Install a SIGTERM/SIGINT handler that kills the bwrap group, then moves whatever exists into `dest` with
    `status: "killed"`. That counts as a failed run, never rerun. Replace `rmtree(rd)` in the except path with the
    same move.
  - Distinguish "no session started" (retryable infrastructure evidence) from "session started" in the record.
    Continue past a failed run instead of `break`.
  - Catch export errors inside `after`.
  - Make `slurm.py plan` refuse jobs where `count × wall_s` exceeds `time`.
  - Add a `sweep` that refuses to start while stale `run-*` folders exist in the work root, and delete them
    (encrypt them first if they come from author or ceiling sessions).

### M2 (major): the self-test is bypassed by a case folder that is a symlink into `private/` or another case
- **Where:** `e0/sandbox.py:172-197` (`host_problems`), `run_answers.py:105`, `run_trials.py:267`,
  `ceiling_check.py:84`.
- **What is wrong:** `host_problems` flags a bind source that *contains* a forbidden root. A source that *lies
  inside* one is exempt for every intended bind, so `/case` may resolve into `private/`. The in-sandbox half checks
  only host names of forbidden roots, which are never bound, so it cannot see forbidden content reached through
  `/case`.
- **Failure scenario:** a decrypted archive or a hand-made case folder has `public/c1 -> ../private/c1`. The
  self-test reports ok and the session reads `/case/gold.json`. `sym_probe.py` reproduces this: "selftest ok: True
  []" and then `{"gold": 1}`.
- **Fix:**
  - Require that the case folder is a real directory (`not is_symlink()`), that
    `realpath(case) == realpath(cases_root)/<case>`, and that no file below it is a symlink or has `st_nlink > 1`.
  - Generally, run the "lies inside a forbidden root" check for every bind, with the exemption limited to the exact
    intended path (case folder, interpreter prefix, CLI folder, declared extras) after realpath.
  - Add a test with a symlinked case.

### M3 (major): the pair normaliser deletes whole lines (often whole paragraphs) on broad patterns
- **Where:** `normalise.py:89-100`, `markers.json:233-241`.
- **What is wrong:** every `line_patterns` match drops the entire line. Markdown deliverables usually hold one
  paragraph per line, and several patterns occur in ordinary physics prose: `hep-statistics`, `section plan`,
  `paper plan`, `/case/`, `Read tool`. The phrase pattern also strips any `name.tex`/`name.md` token mid-sentence
  (`"The amplitude A.tex is"` becomes `"The amplitude is"`).
- **Failure scenario:** `norm_probe.py` turns a two-paragraph candidate answer ("We follow the paper plan agreed with
  the collaboration and find a 3.4 sigma excess…" / "…the hep-statistics combination") into an empty draft
  (`('', 2)`). The user's blind check then judges a mutilated draft, and the sanity veto (§6.7 rule 4) is biased.
  The key records only a count.
- **Fix:**
  - Remove only the matched span, or the sentence, never the line.
  - Restrict line deletion to lines that consist only of a path or tool log.
  - Record removed characters and words per draft in the key, and stop (exit 1) for manual review when more than a
    small share (for example 2 %) of a draft's words would go.
  - Add tests with prose containing these words.

### M4 (major): ceiling-check graders are never calibrated in any checked sense, and can read the calibration answers
- **Where:** `ceiling_check.py:150-191` (`score` ignores `calibration.json`); `prompts/ceiling-grader.md:318-320`;
  `ceiling_check.py:128` (all of `AUTHOR/<evaluation>` bound, including `private/calibration/`).
- **What is wrong:** §6.5.2 requires two graders "calibrated on the author's calibration items", and §6.2 carries
  over hep-review's calibration rule. Calibration verdicts are written but never compared with expected verdicts.
  An uncalibrated grader's votes decide drop, NR and keep. The calibration gold also sits in the bound folder, so a
  calibration check would be meaningless anyway. The README admits the first half.
- **Failure scenario:** a grader that misreads items (for example holds every must-not item) still decides which
  items move to NR. Items the baseline would fail are discarded as "held".
- **Fix:**
  - Run calibration as a separate grader step. Bind the calibration outputs and items but not their expected
    verdicts, which stay in a separate `private/calibration-key/` that is masked.
  - Score calibration agreement on the host. Gate the grader's case grades on passing (the four kinds: defect,
    correct control, insufficient information, correct but different). Record the result in `shares.json`.

### m1 (minor): the auth-error classifier is too broad, so a started session can be rerun
- **Where:** `e0/stream.py:398,443-448`.
- **What is wrong:** any error result with zero assistant events whose text contains "token", "auth" and so on
  becomes infrastructure evidence and is resubmitted. "prompt is too long: 250000 tokens", "max_tokens" or a 400
  error after the first API request all match.
- **Fix:** match explicit authentication signals only: HTTP 401/403, "OAuth token has expired", "Invalid API key",
  "/login". Record the matched text in `infra-evidence.json`.

### m2 (minor): token lifetime is not tied to the session wall time
- **Where:** `e0/sandbox.py:352-355`; `e0/cli.py:319,324`.
- **What is wrong:** the default `--min-token-minutes 60` equals the default `--wall-s 3600`. A longer E-R trial
  (`--wall-s 7200`) can lose its token mid-session. That trial then counts as failed and is never rerun, which fails
  the engineering gate.
- **Fix:** require `left_min ≥ wall_s/60 + margin`. Also record as a limitation, unverified, that the user's own
  interactive CLI refreshing its login could invalidate the access token in flight. This is the reverse of the §6.1
  item 5 rationale under the user's design change.

### m3 (minor): a model-written token can reach outputs, graders and pair files unnoticed
- **Where:** `e0/session.py:134-150`.
- **What is wrong:** sandboxed Bash can `env > /out/x`. The limitation is recorded, but nothing detects it.
- **Fix:** after `_finish`, scan `dest` for the credential value (and its base64 form) and record `token_leak: true`.
  Redact before normalising and before writing to the shared filesystem.

### m4 (minor): host paths visible in `/proc/self/mountinfo` reveal the evaluation, version and round
- **Where:** `e0/session.py:35`, and the case bind.
- **What is wrong:** `sb_probe.py` shows the full bind sources. In real runs that is `$TMP_LOCAL/pq-e0-u/run-<case>__candidate__r2-…`,
  `…/snapshots/<commit>/…` and `…/sealed/quality/public/<case>`, so the model can tell it is a held-out evaluation
  and which arm it is in.
- **Fix:** use opaque run-folder names (random only), stage the snapshot and case under opaque names, and record the
  mapping in `record.json`.

### m5 (minor): the E-R store export runs on the host, outside the sandbox
- **Where:** `run_trials.py:202-218`.
- **What is wrong:** `review.py export` runs with the host interpreter, full environment and filesystem on a store
  the model wrote.
- **Fix:** run export and verify-export in a bwrap with only the snapshot (ro) and `/store` bound.

### m6 (minor): the E-W pre-freeze simulation's model is simplistic, and no decision mode mirrors it
- **Where:** `simulate.py:255-270`.
- **What is wrong:** items are i.i.d. with one hold rate per case, with no run-level random effect and no per-item
  rates. P(pass|δ) can be off in either direction. There is also no `permutation.py` decision mode that applies
  rules 1–3 exactly as `simulate.one()` does (rule 2 pools quality and NR for max-T; rule 3 pools a single
  critical-failure indicator). The frozen simulation and the real decision can therefore diverge.
- **Fix:** add per-item rates from the spike and a run-level beta effect with a sensitivity setting. Add
  `permutation.py decide`, used by both.

### m7 (minor): the E-R coverage check measures against the wrong target
- **Where:** `simulate.py:351-353`.
- **What is wrong:** coverage is measured against the mean of the drawn instances' true D, not the population mean.
  `er_probe.py` gives 0.995 vs 0.973 at N=16, so the reported coverage is optimistic.
- **Fix:** use the population mean, or report both.

### m8 (minor): permutation.py silently tolerates missing grades and a missing scipy
- **Where:** `permutation.py:136`, `permutation.py:98-102`.
- **What is wrong:** a missing item grade counts silently as not held. Without scipy, the t interval silently falls
  back to the normal quantile, which is 13 % narrower at n=10 and depends on the environment.
- **Fix:** refuse missing grades, and refuse to run without scipy (or embed the t quantile).

### m9 (minor): ceiling-check bookkeeping gaps
- **Where:** `ceiling_check.py:150-191`.
- **What is wrong:**
  - `score --replacement` without `--cases` reports every case without replacements as missing (exit 3).
  - `shares.json` has no "replaced" count (§6.5.5 asks for moved, replaced and dropped shares).
  - `baseline --replacement` without `--cases` reruns every case.
- **Fix:** restrict to cases that have replacement items, and add a `replaced` count.

### m10 (minor): normaliser `graders` mode never checks for missing planned runs
- **Where:** `normalise.py:127-157`.
- **What is wrong:** the docstring promises exit 3 when a planned run is missing, but only `pairs` checks.
- **Fix:** take the plan, report missing or blocked runs, and record residual version cues for graders (§6.6
  "recorded").

### m11 (minor): reachability facts undercount
- **Where:** `e0/stream.py:456-468`.
- **What is wrong:** references read through Bash (`cat`/`sed` of `/plugin/.../references/…`) and scripts run after
  `cd …/scripts && python3 review.py` are not counted. Subagent tool uses are not attributed to a reviewer, although
  §6.8 asks whether "each reviewer" opened the figures.
- **Fix:** parse Bash commands for reference paths and the cwd, and record `parent_tool_use_id`.

### m12 (minor): I1–I3 grader statements are degenerate in places
- **Where:** `integrity-items.json` (I2-01, I2-03), generated by `convert_integrity.py:295-303`.
- **What is wrong:** I2-03 reads "The text states the limitation: look." and is unjudgeable. I2-01 ("states:
  ledger") rewards echoing the prompt's vocabulary rather than an observable integrity property. Procedure fields
  (`skill`, `handoffs`) are correctly excluded.
- **Fix:** hand-word the statements for substring-only fields (for example "says where the identifier could be
  looked up"), keeping the substring as the cross-check. Merge I2-01 into I2-02.

### m13 (minor): defaults that break under Slurm
- **Where:** `e0/cli.py:313,334`.
- **What is wrong:** `--claude-bin` defaults to `shutil.which("claude")`, which under `--export=NONE` (minimal
  PATH) gives "CLI binary not found". The work root name falls back to `pq-e0-user` when USER is unset. The work
  root's 0700 mode is not enforced when the folder already exists.
- **Fix:** make `--claude-bin` and `--interp-prefix` required in `slurm.py` job commands. Use `os.getuid()` in the
  folder name, and `chmod` the work root to 0700, refusing if it is not owned by the user.

### m14 (minor): localhost services are reachable from the sandbox
- **Where:** recorded limitations.
- **What is wrong:** with the network namespace shared, sandboxed Bash can connect to the host's localhost services:
  23 listening TCP sockets on this login node.
- **Fix:** add this to the limitations beside the open network, and prefer compute nodes, where fewer user services
  listen.

## Verdict

**Not ready to sign off T2.**

- **What is sound:** the bind construction itself. The probe shows no private, other case, outputs, WR, worktree,
  main checkout, `~/.claude`, `~/.codex`, HOME, `/ceph` beyond the interpreter path, Slurm or munge, and the PID
  namespace is private. CLI state freshness, credential handling and the exact statistics are also sound.
- **What blocks:**
  - Two critical custody and measurement defects: C1 (the discarded attempt is graded) and C2 (the author's
    plaintext transcript survives sealing).
  - Four major defects: M1 (no cleanup on kill or crash, and the plan halts), M2 (a symlinked case bypasses the
    self-test), M3 (whole-paragraph deletion in pair files), M4 (graders are not calibrated).

Each has a small, testable fix. After the fixes, the T2 dry run on a Slurm node should also exercise a killed job and
an infrastructure retry.

## Disposition (fix round 1, by the E0 author; coordinator decisions)
All critical (C1, C2) and major (M1–M4) findings fixed with tests; minors m1, m3, m6–m13 fixed, m2, m4, m5, m14
fixed in part and documented in `infra/README.md`. Tests: 51, all pass. Coordinator decisions: graders calibrate in the
same session as grading (key hidden from them, scored on the host); the sweep's "started" criterion (assistant event in
the buffered stream) is accepted and documented as a limitation.

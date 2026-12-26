# E-S2: multi-step statistics review, held-out suite G4

Frozen by the commit that adds `FREEZE.sha256`. Protocol id `rp-es2/1`. A copy of the [G3 protocol](../g3/frozen-protocol.md), which applies wherever
this file is silent. It must be committed before the suite exists.

## 1. What differs from G3

| Item | G3 | E-S2 |
|---|---|---|
| Author | Codex, from a brief | `infra/gen_stats.py`: scripts from 9 analysis families written by the developer; no model writes a case or an answer |
| Answers | Codex oracles | computed twice by different routes; a mistake is used only if it changes a stated result by more than 0.5 % |
| Host | Claude Code on macOS | `claude-code-cli-linux` in the E0 sandbox, network limited to the model API |
| Coordinator | the developer's session | a fresh headless session per trial, `infra/prompts/stats-coordinator.md` |
| Graders | two Claude and Codex, unanimous | two sonnet graders (forward, reversed), opus on splits; two agreeing graders decide |
| Defects per instance | exactly 2 in effect | 2 to 4, at least 6 instances with more than two |
| Interrupted trials | not foreseen | a usage-limit interruption, a failure before the first model turn, a session killed from outside, a job lost with its node and a session that ends because the API gave no response (error type `no_response` of the main session alone, whatever was already written; user's decision of 2026-12-26, before the freeze) are rerun once; both attempts kept; a second interruption is a failed trial |
| Plugin | the version of G3 | `FINAL_HEAD` |
| What a reviewer may write | findings | findings, queries, observations |
| Calibration items | written by Codex, held out | 12 written by the developer, public in `gen_stats.py`; the best constant answer scores 0.5 |
| Verifier | none | none: the driver asks for no verification, so the new verification step is not tested |

Effect on the comparison with G3:

- **Graders.** The detection rate can come out higher than under unanimity. The rate when both sonnet graders accept is
  reported beside it (`stats_review.py extra`).
- **Queries.** An objection that was a false alarm in G3 can now be a query. The number of correct instances with a material
  query is reported beside the false-alarm rate, and the claim names both.

## 2. Suite

20 instances, ids `q` and 8 hex digits, 800 to 2,000 words, text and JSON: 12 with 2 to 4 mistakes, 5 correct (at least 3
unusual but correct), 2 with a withheld input, 1 correct with a requirement the plan does not cover. Every family at least
twice.

## 3. Custody

1. The user starts the build (`infra/custody.sh build g4`; author folder `WR/author`, mode 0700). `gen_stats.py build` draws 256 random bits as its seed, writes them only to
   `private/seed.json` and never prints them. The public ids come from the seed and cannot be guessed from the code.
2. `gen_stats.py verify` recomputes every answer. The control audit (`control_audit.py`, base cards) lists possible problems of the
   5 correct instances; the user reads the major ones.
3. The user runs `custody.sh finish g4` (`seal_stats.py seal`) and `custody.sh encrypt g4`, which encrypts the author folder with a passphrase kept off the host, reads it back and deletes the plaintext.
4. `commitments.json` is committed before the first trial, the digests of all trials before the private part is decrypted.
5. After the reveal, `seal_stats.py verify` recomputes every answer. An instance that fails is unscorable and listed.

The developer context knows the generator's families and mistakes, not which were drawn. A control on which the audit
finds a major problem is judged by the user, in writing, since a recomputation cannot settle a question of method. If the user
confirms one, this suite is discarded before sealing, the generator is corrected, and a new suite is built from a new seed. No
instance is dropped, so the suite always has 20.

## 4. Runs

3 trials per instance, 60 in all, snapshot of `FINAL_HEAD`, `claude-opus-5-5`, every trial with a store of its own and the context
`s2-<instance>-t1` in it (the trial number is in the run id), `--network api-only`, `--budget-usd 5`, order shuffled within each
round.

## 5. Measures and claim

As G3 section 4: detection over (trial, defect) pairs with a 95 % Clopper-Pearson interval, overall and by tag; false
alarm on correct instances: any finding or `violated`, also a finding later refuted; withheld inputs named; plan gap flagged;
findings outside the answers listed. Because the pairs of one instance are not independent, an interval over instances (BCa) is reported
beside it. Queries and observations are not findings.

`hep-review/statistics-multi-step` returns to `evaluated-scope` if the engineering gate passes on all 60 trials, every grader
reproduces the calibration labels (one fresh replacement per grader, also for a third grader that leaves a split open; what is open then stays unadjudicated) and isolation is met; otherwise `pilot-checked-scope` with the reason. No pass
threshold. Warnings: detection below 0.8, false alarm above 0.2. The claim says that no verifier takes part in this path.

## 6. Limits

Script-generated analyses with uniform prose, written by the developer, who also wrote the review rules; injected
mistakes; one model family reviews and grades; a small number of correct instances (15 trials), so the false-alarm interval is wide.

## 7. Freeze list

This file; `run-stats.sh` (every command with every option); `infra/author_build.py`, `custody.sh`, `launch_trials.py`, `launch_step.py`, `steps.sh`, `check_run.py`, `gen_stats.py`, `stats_families.py`, `seal_stats.py`, `control_audit.py`, `stats_review.py`, `intervals.py`, `e0/`,
`run_trials.py`, `prompts/stats-coordinator.md`, `prompts/stats-grader.md`, `prompts/control-auditor.md`; `../g3/run_g3.py`,
`../pilot/g2x/run_g2x.py`, `../pilot/run_pilot.py`, `../pilot/g2x/grader-instructions.md`; the mutation catalogue. Digests in
`FREEZE.sha256` beside this file.

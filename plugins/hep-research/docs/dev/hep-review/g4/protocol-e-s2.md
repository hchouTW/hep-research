# E-S2: multi-step statistics review, held-out suite G4

**DRAFT, not frozen.** Protocol id `rp-es2/1`. A copy of the [G3 protocol](../g3/frozen-protocol.md), which applies wherever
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
| Interrupted trials | not foreseen | a usage-limit interruption or a failure before the first model turn is rerun once; both attempts kept |

Because the graders differ, the detection rate can come out higher than under G3's unanimity. The rate under "both sonnet graders
accept" is reported beside it, as the closest to G3's rule.

## 2. Suite

20 instances, ids `q` and 8 hex digits, 800 to 2,000 words, text and JSON: 12 with 2 to 4 mistakes, 5 correct (at least 3
unusual but correct), 2 with a withheld input, 1 correct with a requirement the plan does not cover. Every family at least
twice.

## 3. Custody

1. The user makes a secret seed that does not start with `test-` and keeps it off the host.
2. The user runs `gen_stats.py build` in the author folder, then the control audit (`control_audit.py`, base cards), and
   `gen_stats.py verify`.
3. The user runs `seal_stats.py seal`, encrypts the author folder with a passphrase kept off the host and deletes the plaintext.
4. `commitments.json` is committed before the first trial, the digests of all trials before the private part is decrypted.
5. After the reveal, `seal_stats.py verify` recomputes every answer. An instance that fails is unscorable and listed.

The developer context knows the generator's families and mistakes, not which were drawn. A control on which the audit
finds a major problem is checked by its recomputation; if the problem is real the instance is dropped and named.

## 4. Runs

3 trials per instance, 60 in all, snapshot of `FINAL_HEAD`, `claude-opus-5-5`, contexts `s2-<instance>-t<k>`, cap USD 5 per
trial, order shuffled within each round.

## 5. Measures and claim

As G3 section 4: detection over (trial, defect) pairs with a 95 % Clopper-Pearson interval, overall and by tag; false
alarm on correct instances: any finding or `violated`, also a finding later refuted; withheld inputs named; plan gap flagged;
findings outside the answers listed. Because the pairs of one instance are not independent, an interval over instances (BCa) is reported
beside it. Queries and observations are not findings.

`hep-review/statistics-multi-step` returns to `evaluated-scope` if the engineering gate passes on all 60 trials, every grader
reproduces the calibration labels and isolation is met; otherwise `pilot-checked-scope` with the reason. No pass
threshold. Warnings: detection below 0.8, false alarm above 0.2.

## 6. Limits

Script-generated analyses with uniform prose, written by the developer, who also wrote the review rules; injected
mistakes; one model family reviews and grades; a small number of correct instances (15 trials), so the false-alarm interval is wide.

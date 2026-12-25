# hep-review support matrix

What hep-review supports, and on what evidence. A row is never stronger than what was measured. Claims live in
`assets/claims.json`; they are written and checked through the claim lifecycle in
`scripts/hep_review_support/evaluation.py`, never by hand. A changed packet text, validator, reader or requirement
moves a live claim to needs-reassessment. A claim names the host capabilities it requires, not a host
([capability claims](evaluation-and-claims.md#capability-claims)); both claims require a fresh-context subagent (observed),
and that file isolation and transcript writing were observed, with either result.

## Review capability

| Domain / method | Format | Material | Measured on | `claude-code-cli-linux` | `claude-code-cli-macos` | Tier | State | Evidence |
|---|---|---|---|---|---|---|---|---|
| Statistics: assumption check + recompute (0.1%) (`hep-review/statistics-single-page`) | text + JSON | single page, up to 3 planted defects, closed-form checks | `claude-code-cli-macos`, before the fingerprint changed | applies by capability | applies by capability | R2 | **needs-reassessment** (was pilot-checked-scope) | G2, g2h, g2x: 141 trials, 0 content misses, 0/39 control false alarms; the packet text and validator changed after these pilots |
| Statistics, multi-step (`hep-review/statistics-multi-step`) | text + JSON | 800-2,000 words, two interacting planted defects (numerical and convention defects included) | `claude-code-cli-macos`, before the fingerprint changed | applies by capability | applies by capability | R2 | **needs-reassessment** (was evaluated-scope) | G3: defect detection 71/72 (95% CI 0.925-0.9997), false alarms 0/15 (CI 0-0.2181); more than two defects per instance not measured; the material reader changed after G3 (LaTeX reader added, 2026-12-07), so the claim's fingerprint changed |
| Manuscript text (argument, numbers) and its citations (per-sentence support): [manuscript card](domains/manuscript.md), [citations card](domains/citations.md) | text, Markdown, LaTeX (experimental reader) | synthetic manuscripts up to 12,000 words, up to four planted defects, English and Traditional Chinese; presentation-level only | `claude-code-cli-linux`, inside the E0 sandbox | no claim | no claim | R2 in 70 of 74 completed trials, R1 in 4 (computed by the kernel) | **not claimed** (measured once; no review-capability claim: the engineering gate did not pass, so the lifecycle allows none) | E-R (paper-quality, 2026-12-09): 26 held-out instances, 78 planned trials, 74 completed (4 cut by an account usage limit). Detection D 0.972 (95% interval 0.908-1.0, N 16 defect instances); 37/37 planted defects found in a majority of their trials; precision 1,475/1,649 = 0.894; false alarms on 21/21 control trials (a finding the adjudicators rejected; 11/21 major), above the 0.2 warning level; 6/6 missing-input trials named the missing input. Adjudicator calibration did not discriminate (its material showed the expected verdicts). Synthetic manuscripts by one model family; path: the frozen coordinator prompt, not the hep-authoring entry route |
| Any other domain: measurement design, detector, theory, ML, code | any | any | none | no claim | no claim | any | **not-run** | none; route measurement-design review to hep-measurement |

Manuscript review path: a request to review a manuscript enters through hep-authoring (the entry point, which writes and referees); a **recorded** manuscript review runs here, with obligations from the manuscript and citations cards, and its achieved tier comes from the records like any other review. hep-authoring's lens engine (its own `review.py`; [independent review](../../hep-authoring/references/independent-review.md)) keeps design documents and other plain-text deliverables.

## Records and tiers

| Capability | State | Evidence |
|---|---|---|
| R0 consultation, R1 recorded review, R2 floor (non-author, fresh context, no other evaluations seen) | supported (engineering) | G1; `tests/contracts/test_hep_review_*.py`, `tests/skills/hep_review/` |
| R3 controlled evaluation | **unsupported on both measured hosts** | needs runtime restrictions neither host enforces (`runtime_restrictions_enforced` false in each profile) |
| Commit log, head continuity, checkpoints, fork and migration, export / verify / import | supported (engineering) | G1 and the freeze review; persistence across sessions (H5) and checkpoint round trip (H6) unknown on `claude-code-cli-macos`; observed on `claude-code-cli-linux` inside the E0 sandbox (Hosts below) |
| Schema 1.0.0 (hep-review/1); 0.x records readable and labelled experimental | supported | freeze review; golden 0.1.0 layer-1 bytes |
| Submission fidelity | digest-bound or file-transfer supported; host-transcript **unsupported** on both measured hosts (reviewers can write transcripts) | host profile H2, H4 |

## Optional extensions (spec T05–T07)

| Extension | State | Why |
|---|---|---|
| T05 formats: LaTeX source (`.tex` and its literal `\input`/`\include` files) | **experimental** (engineering tests only; no review-capability claim) | raw bytes stay the material of record; a derived plain-text view (`latex-plain-text/2`, `scripts/hep_review_support/latex_reader.py`) with a line map back to source file and line, `\newcommand` result macros and siunitx numbers expanded or listed as unexpanded, unsupported constructs listed; recorded in the manifest's optional `rendering` |
| T05 formats: Python AST, source/PDF mapping | **unsupported** (not built) | no PDF mapping: findings cite the LaTeX source, never a PDF page; would need their own readers, negative cases and evaluation |
| T06 controlled tools: argv, environment, permissions, timeouts, execution provenance | **unsupported** (not built) | the host cannot enforce the limits, so any claim would be unenforced |
| T07 evidence-based carry-over | **unsupported** (not built) | depends on T05/T06 |

## Hosts

| Host | State |
|---|---|
| Claude Code CLI, macOS (`claude-code-cli-macos`) | measured (T0S H1–H4); H5/H6 unknown |
| Claude Code CLI, Linux (`claude-code-cli-linux`, selected by `HEP_REVIEW_HOST_PROFILE`) | measured 2026-12-07 **inside the E0 bwrap sandbox only** (HP1–HP6, V-06; H5 observed for a node-local store on one node, H6 observed): fresh context and file-transfer work, so R2 is reachable; observed weaknesses: a reviewer can read sibling drop files and write its transcript folder, runtime restrictions are not enforced, no filesystem isolation between reviewers (R3 unsupported); use outside the sandbox **not measured** |
| Any other host (Claude Code on Windows, Cowork, Codex as reviewer host) | **not-run**: re-measure the host profile before relying on it |

**Done when** the host in use is named by id and its row says where it was measured and what was not.

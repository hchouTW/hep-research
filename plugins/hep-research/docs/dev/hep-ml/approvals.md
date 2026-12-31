# Approvals and cluster values (P4)

Date 2026-12-28. Origin: `author` (answers of that day), `discovered` (driver `facts`) or `default` (task file).

| Value | Setting | Origin |
| --- | --- | --- |
| Adoption | D1 to D8 and the defaults of the open questions; agents, at most 8 at once | author |
| Partition, account, QoS | as in `config.json` of the work root; longest job 4 h | author; QoS discovered |
| Nodes left out | a few nodes, listed in `config.json` of the work root: excluded by the author in earlier tasks on this site | earlier tasks |
| Checkout | A separate clone, `<top>`; the other tasks have their own. Moved from the home folder to the shared file system on the first day, because the home quota was full | author; new place: orchestrator |
| Work root | `<work root>`, on the shared file system, outside every Git project | author |
| Test environment | `<work root>/env/py313`; download of the pinned packages into the work root | author |
| Budget | 1,000 core-hours; 128 cores at the same time | author |
| Memory and array size per job | 64 GB, 500 tasks | default of the driver |
| Submit and cancel this task's own jobs, remove its run worktrees | yes, within the budget | author |
| GPU | none; the GPU check of WP-D is `not-run` | default |
| Push, draft pull requests, merge into `main`, release, `gh` writes | no; replaced on 2026-12-30 by "allow push, merge, PR, release", see below | author |
| Paid model runs; public data (WP-M2) | no | author |
| Q1: up to 5 more core-hours, beyond 1.5 times its card and from the 30% reserve, for its final checks (2026-12-28) | yes; Q1 only | author |
| Q3: up to 3 more core-hours, beyond 1.5 times its card; I: up to 6 more, within its own limit; both from the 30% reserve (2026-12-28) | yes; these two only | author |
| FIX-2: up to 4 more core-hours, beyond 1.5 times its card (22 in all), from the 30% reserve (2026-12-29) | yes; FIX-2 only | author |
| Packages L, K and H, parked for the budget, are done after all (2026-12-29: "do three package L, K, H", after options with estimates). Limits from those estimates: L 17.6 core-hours in all, K 60, H 70, also from the 30% reserve | yes; these three only | author |
| Total budget raised from 1,000 to 1,100 core-hours, for the packages L, K and H (2026-12-29: "allow use more core-hour", answer to exactly this question). Report at 80% of it (880) | yes | author |
| P0 release branch: take in PR #540 and repeat the affected tests; no other session merges into `main` until the release is out (2026-12-29: "yes") | replaced by the next row | author |
| Order of releases: the AMS-02 data of PR #540 first, as 0.95.0, by another session; then the hep-ml corrections as 0.96.0 (2026-12-29: "go ahead"). Not included: signatures, push, publication | yes | author |
| Stop of 2026-12-29 ("stable finish current jobs. stop new jobs."), lifted on 2026-12-30 ("go ahead task") | done | author |
| Order of releases, as reported by the author's other sessions on 2026-12-30: 0.95.0 AMS-02 data, 0.96.0 statistics, 0.97.0 trigger fixes with PR #544 and #545, then the hep-ml corrections | yes; replaces the row above | author |
| WP-H: cluster jobs of its worker for the study and the broken variants, at most 20 core-hours in round 2 (2026-12-30) | yes | author |
| WP-H: a second worker, with its cluster jobs, within the 70 core-hours of WP-H (2026-12-30: "yes, let a new worker take over H") | yes | author |
| FIX-4: up to 7 core-hours in all, instead of 4.5 (2026-12-30) | yes | author |
| FIX-8: up to 11 core-hours in all, instead of 8.5 (2026-12-30: "yes, allow FIX-8 up to 11 core-hours") | yes | author |
| FIX-7: up to 13 core-hours in all, instead of 8.5 (2026-12-30: "yes, allow FIX-7 up to 13 core-hours") | yes | author |
| FIX-7: up to 16 core-hours in all, instead of 13 (2026-12-30: "yes, allow FIX-7 up to 16 core-hours"); total budget stays 1,100 | yes | author |
| Correction of the ROOT reading in `train_bdt.py` as release 0.99.1, after 0.99.0 (2026-12-30: "yes, 0.99.0 first, then publish the correction as 0.99.1") | yes | author |
| Correction of `trigger_emulation_check.py` (hep-detector) and its release after 0.99.1 (2026-12-30: "yes, correct trigger_emulation_check.py and publish it after 0.99.1") | yes | author |
| Push, pull request, merge and release for this task (2026-12-30: "allow push, merge, PR, release") | yes, with all checks green; replaces "not allowed" above. Signatures in the ledger stay with the author | author |
| Sign-off pack for 0.98.0, decisions 1 to 6 (2026-12-30: "agree with your recommendations"): sign the two S1 entries; release all eight corrections (choice A); no advisory for BDT-EVENT-KEY-FORM; S4 for BDT-KEY-COLUMN-LENGTH; older fault 1 first, then 2 and 3, the others later; number 0.98.0 | yes; the signatures and the waiver are made by the author with step 1 | author |
| Decision 7, publishing 0.98.0 (steps 2, 3, 5 to 7) | the author signed; merged as PR #549 on the author's word; 0.98.0 is public since 2026-12-30, published by another session of the author together with PR #546 | author |
| CI time limits (2026-12-30: "rebalance CI for improve timing") | the limits stay, the parts are split better | author |
| CI, length of the parts (2026-12-31: "require each part should be less than 30 min") | yes | author |
| CI, speed (2026-12-31: "try to improve CI") | savings in the tests and static checks; the proposals for the rest are answered below | author |
| Sign-off pack after FIX-9 and the clean-up (2026-12-31: "yes, agree with your recommendations, but we have new release (working). modify plan") | two more ledger entries, for the faults with labels; the commits are pushed with the author address they have; neutral words for partition, account, QoS and nodes in the records, the history stays; the plan follows release 0.100.0 of another session | author |
| Git history of the three ROOT test files (2026-12-31: "yes, agree with both recommendations", answer to this and the next row) | the history stays as it is and may be pushed. Earlier versions of these files hold the network address of the node that wrote them; the present versions do not, and the rule `host-in-uuid` of `tools/check_packaging.py` refuses it in new ones | author |
| CI, complete optional suites (2026-12-31, same answer) | weekly instead of on every push to `main`; the job `hostile-units` stays on every push | author |
| Sign-off of the 14 new ledger entries, 11 S1 and 3 S2 (2026-12-31: "yes, accept all 14 entries and enter my signature") | entered in the ledger with commit 5a9355bc8. The question also named the two `regression_of` links, which are confirmed with it: STUDENT-T-QUANTILE-RANGE to ML-SMALL-C10, and SURROGATE-DOMAIN-UNITS to ML-DOMAIN (for the networks only) | author |
| GPU tests (2026-12-31: "yes, run the GPU tests on V100 before the release") | yes, on V100; the release goes out without a test on the RTX PRO 6000, whose last result is of 2026-10-11 | author |
| Total budget raised from 1,100 to 1,250 core-hours (2026-12-31: "yes, raise the limit to 1,250 core-hours") | yes, to repair the older faults 2 to 7 of the first sign-off pack after release 0.101.0; report at 1,220 | author |
| Secret scan: one known false positive (2026-12-31: "yes, add the exception and continue with the release") | yes, a commit hash after the word `event_keys`; asked for as `.gitleaksignore`, entered in `.gitleaks.toml`, because the path rules refuse a new file | author |
| Still open for the author | paid model runs, the public benchmark WP-M2, more than 1,250 core-hours, and the signature of any later ledger entry | author |

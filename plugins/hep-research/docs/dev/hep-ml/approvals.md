# Approvals and cluster values (P4)

Date 2026-12-28. Origin: `author` (answers of that day), `discovered` (driver `facts`) or `default` (task file).

| Value | Setting | Origin |
| --- | --- | --- |
| Adoption | D1 to D8 and the defaults of the open questions; agents, at most 8 at once | author |
| Partition, account, QoS | `edr1-al9_short_serial`, `ams`, `normal`; longest job 4 h | author; QoS discovered |
| Nodes left out | `hpa-wn[06-09]`, `hpa-wn23`: excluded by the author in earlier tasks on this site | earlier tasks |
| Checkout | A separate clone, `<top>`; the other tasks have their own. Moved from the home folder to the shared file system on the first day, because the home quota was full | author; new place: orchestrator |
| Work root | `<work root>`, on the shared file system, outside every Git project | author |
| Test environment | `<work root>/env/py313`; download of the pinned packages into the work root | author |
| Budget | 1,000 core-hours; 128 cores at the same time | author |
| Memory and array size per job | 64 GB, 500 tasks | default of the driver |
| Submit and cancel this task's own jobs, remove its run worktrees | yes, within the budget | author |
| GPU | none; the GPU check of WP-D is `not-run` | default |
| Push, draft pull requests, merge into `main`, release, `gh` writes | no | author |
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

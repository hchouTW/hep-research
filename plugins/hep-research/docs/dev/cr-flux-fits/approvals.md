# cr-flux-fits approval queue

Orchestrator only (§0.13). Verdict files live in `$CRFLUX_OUT/approvals/<request id>.json`.

| Request id | WP | Kind | Campaign | Campaign kind | Bundle digest | Config hash | Chunk ids | Runs/chunk | Attempts | Resources | Est. core-h | Run-worktree commit | Approver (agent id) | Verdict | Submission id |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| ENV-r1-probe-pilot | ENV | pilot | probe-pilot | probe | 6e2666a3…ce68 | 6ebbdb51…7e1f | c0000 | 0 | 2 | 1 CPU, 2000 MB, 01:00:00, edr1-al9_short_serial | 1 | eabb7868a | APPR-ENV-r1-probe-pilot (a6042e4c51f9453ff) | APPROVE (verdict file $CRFLUX_OUT/approvals/ENV-r1-probe-pilot.json, all items pass) | s001 (Slurm 7866744) |
| ENV-r1-build-usine | ENV | pilot | build-usine | build-usine | aeea35f0…70c | ca99109b…cc | c0000 | 0 | 2 | 1 CPU, 2000 MB, 01:00:00, edr1-al9_short_serial | 1 | eabb7868a | APPR-ENV-r1-build-usine (a7421751cab6a7dd8) | APPROVE (verdict file $CRFLUX_OUT/approvals/ENV-r1-build-usine.json, all items pass) | s001 (Slurm 7866746) |
| ENV-r1-build-dragon2 | ENV | pilot | build-dragon2 | build-dragon2 | a8b0fdf9…fcc | e6bc617d…9 | c0000 | 0 | 2 | 1 CPU, 2000 MB, 01:00:00, edr2-al9_short_serial | 1 | eabb7868a | APPR-ENV-r1-build-dragon2 (a30a2d6839e2f8d34) | APPROVE (verdict file $CRFLUX_OUT/approvals/ENV-r1-build-dragon2.json, all items pass) | s001 (Slurm 7866748) |
| ENV-r2-probe-pilot-2 | ENV | pilot | probe-pilot-2 | probe | 5228f6b2…2b5a | 56e03d94…13de | c0000 | 0 | 2 | 1 CPU, 2000 MB, 01:00:00, edr1-al9_short_serial | 1 | 49847eff7 | APPR-ENV-r2-probe-pilot-2 (a504b146af8c328f0) | pending | — |
| ENV-r2-build-usine-2 | ENV | pilot | build-usine-2 | build-usine | c99d0ca9…8866 | 8dc0bfcb…923b | c0000 | 0 | 2 | 1 CPU, 2000 MB, 01:00:00, edr1-al9_short_serial | 1 | 49847eff7 | APPR-ENV-r2-build-usine-2 (a97ccf72cbe53d1d1) | pending | — |
| ENV-r2-build-dragon2-2 | ENV | pilot | build-dragon2-2 | build-dragon2 | 3ccde41e…c037 | 30b86613…4c99 | c0000 | 0 | 2 | 1 CPU, 2000 MB, 01:00:00, edr2-al9_short_serial | 1 | 49847eff7 | APPR-ENV-r2-build-dragon2-2 (a653110f1c4dfceee) | pending | — |

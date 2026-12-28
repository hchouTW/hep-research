# Follow-ups

| Where | What |
| --- | --- |
| Driver | Local addition at T0: the optional configuration key `exclude` becomes `sbatch --exclude`, because the site has nodes that the author leaves out. No rule on gates, reviews, ownership or budget was changed |
| Driver | Local changes on 2026-12-28 for a slow file system: the checkout of a run worktree no longer holds the state lock, its removal runs in the background, and one array gets at most three eighths of the cores. No rule was changed |
| Test environment | On several nodes (hpa-wn17, hpa-wn19, hpa-wn24) `test_ddp_skeleton_two_gloo_processes` hangs because gloo uses the network interface. Jobs set `GLOO_SOCKET_IFNAME=lo`. The test could set it itself, since it is meant for one node on loopback |

# Hand-over: technical reports for hep-research

This page is for the maintainer. Claude starts with `TASK.md`.

## Start

1. Unpack the folder on the cluster, on shared storage and outside every checkout of hep-research.
2. On a login node, inside `tmux` or `screen`, start Claude in your checkout of hep-research.
3. Fill in the four values in angle brackets and paste:

> Read `TASK.md` in `<folder of these files>` completely, then `execution.md`. The work folder is `<path in the group space>`. Do stage 0 only. You may create the work folder, write `site.json` there and submit up to ten small test jobs (partition `<p>`, account `<a>`, at most 20 minutes and one core each, no model calls). You may clone the repository into the work folder. Change nothing in the repository. Send me the G0 request and wait.

Claude then sends you the G0 request and waits. Until you answer it, the repository is not changed and no evaluation run is paid for.

## What you decide

| When | Decision |
|---|---|
| G0 | start; mode (`stepwise` or `automatic`); evaluation level (`full`, `development`, `none`); cluster limits |
| G1 | paid pilot, models, pass conditions |
| G2 | cost cap for the remaining evaluation |
| G3 | accept the new rules or not; which optional programs to build |
| G4 | paid routing run (does Claude still pick the right skill?), its cap, model and margin (largest accepted drop in correct choices) |
| G5 | merge and release |

In automatic mode you give the answers for G1 to G4 in advance, in the charter at G0. For the first use `stepwise` is the safer choice.

The most useful thing you can add at G0 is one AI report from your own work in which method and argument were missing, with the request that led to it.

## Files

`TASK.md` (start here), `report-requirements.md`, `evaluation.md`, `development-cases.md` (contains a test answer; do not give it to agents that write or read reports), `execution.md`, `phase-b.md`.

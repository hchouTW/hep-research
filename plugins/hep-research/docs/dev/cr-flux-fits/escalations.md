# cr-flux-fits escalation queue

Orchestrator only (§0.9). One row per item.

| # | Date | WP | Type | Evidence | Handling attempted | Affected downstream WPs | Suggested human decision | State |
|---|---|---|---|---|---|---|---|---|
| 1 | 2026-11-22 | P2 | rule-conflict | The P2 card (§P2 step 4) declares provider `emulator-pbar`, but §0.3 step 3 and §0.5 give `adapters/cr-propagation/adapter.json` only to ENV, F1C, G3, P1, N2 and E2 (P0 verifier, check 2) | P0 left adapter.json out of P2's `files`; P2 must declare the emulator without editing adapter.json (e.g. as an `ml-artifact` it owns) or stop at that step | P2, R2 | at CP1 (or when P2 reaches the step): allow P2 an append-only `emulator-pbar` entry in adapter.json after E2 in the adapter merge order, or keep the emulator outside adapter.json | open (notice; sets no state now) |

# Development loop (T5): rule, fixed before any iteration

Decided by the user on 2026-12-25, before any precision change was run. It replaces stop rule (a) of task file 5.5, whose
false-alarm share is saturated (in T3 every review of an unmodified paper held a rejected finding).

Set: the 18 development papers (8 controls, 8 with 11 planted defects, 2 with a missing input). Base: their T3 trials.
Verdicts by two calibrated graders and a third on splits; materiality by two readers and a third on splits, for the base
and the candidate alike.

**(a) The candidate passes** when, on one full pass over the 18 papers, all hold:

1. burden per control (rejected or immaterial findings presented) at most 0.6 times the base's;
2. at least 10 of the 11 planted defects found;
3. material findings per control at least 0.75 times the base's;
4. rejected findings rated major per control not above the base's.

**(c) Otherwise** the loop stops after three iterations, or at the phase-1 usage cap of USD 550 (raised from 400).
Plan: two iterations on 10 papers, then one full confirmation with no change to the plugin after the second.

The set is exposed and each paper has one trial per version; the count of rejected findings went from 5 to 1 and from 6 to 3
between two trials of the same version. The result is a screen: it never supports a claim.

## Papers of the two trial iterations

Drawn before any run, `random.Random(20261225).sample` over the sorted ids of each kind (control, defect, missing input):

| Kind | Ids |
|---|---|
| control | r03f371cd, r124f34c7, r1c7a9c31, r9809ca9b, r9f65793f |
| defect | r1bdeb91f, r3419ea81, r6558df09, rbbe287b8 |
| missing | rac8cdd18 |

An iteration is compared with the base trials of the same papers. Its result decides what to change next; only the full
pass over the 18 papers is judged by rule (a). Coordinator prompt: `coordinator-prompt-precision.md`, which differs from
the base prompt only in triage, verification, report sections, figures and the dispatch limit (8 instead of 6).

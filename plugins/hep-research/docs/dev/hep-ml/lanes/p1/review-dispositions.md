# Answers to review 1 of lane P1

| Finding | Answer | Check |
| --- | --- | --- |
| M1 | Full definition, pp. 18, 19, 23, 24; every other published number checked the same way in `published-numbers.md` | `check_records.py` |
| M2 | Random triggers at the rate of use for training and control, pedestal runs for electronic noise only; table with the case of the reviewer; monitoring list | `test_pile_up_is_missing_in_a_pedestal_run`, `test_pile_up_by_simulation` |
| M3 | Both links go to the section on particle identification (allowed by the orchestrator); every sentence of hep-detector's references that names hep-ml is in an explicit list | `test_every_handoff_reaches_a_section_that_treats_it` |
| m1 | All numbers renewed from the reviewed file of P2 (commit in `numbers-used.json`), open places filled, coverage from that file, sentence on repeated trainings | `check_records.py`, 67 numbers |
| m2 | One clause on what is compared and where | - |
| m3 | Sentence with 1.84 and a link | `test_noise_shared_by_channels` |
| m4 | Marked as reasoning; material and abundance ratio added | terms in the test |
| m5 | Template fit, not a cut; direction of the bias | - |
| m6 | Both sampling rates | `check_records.py` |
| m7 | Entry dropped | - |
| m8 | Likelihood ratio of the samples, tail over total as the simple one | - |
| m9 | Fourth case | term in the test |
| m10 | The rule stands on the page; the link says only where the general subject is | - |
| m11 | Author and ranges | `check_records.py` |
| m12 | All cuts named by the reviewer made, and more; with the additions of M1 to m9 and the results of P2 the page stays above the soft limit (about 30 KB accepted by the orchestrator, now 33 KB) | `reference_inventory.py` (warning) |

Rows added after the card was fixed: pile-up table 0.0006 and 0.006 against a sum over arrival times, 0.03 on the pull width by simulation;
shared noise 0.006. The rows and tolerances of the card are unchanged; L1 and L3 now cover all references of hep-detector.

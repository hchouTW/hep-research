# WP-F: review findings

Reviewer: a fresh-context agent that did not write the package, on commit `2166b6de2`. 0 critical, 1 major (process), 6 minor. Every finding was checked before it was applied; none is disputed. Commits: a = `cfed06a95`, b = `6bfe0a250`, c = `5fc1afa24`.

| Finding | Rank | Verified how | Disposition | Commit |
| --- | --- | --- | --- | --- |
| F1 two criteria of the card not met as registered | major, process | own simulation with other code and another seed: mean -2 ln(lambda) 157, none of 1000 accepted; quadrupole divided by 2.4: 32.1 and 7 accepted; d = sqrt(3) a_10 | resolved: the author approved a replacement for each criterion on 2026-12-24; the card is registered again, the original criteria stay in the log as not met | c |
| F2 "before looking" reads as a rule of Billoir and Deligny | minor | paper, abstract and Sec. 5.5 | fixed: "Our rule" in its own sentence, the paper cited for the reason | a |
| F3 L too low is not the only cause of a shift at L + 1 | minor | isotropic sky, exposure wrong by 0.1 sin^2(delta): false dipole 0.076, p = 8e-4 at L + 1 with 100,000 events | fixed: "L too low or exposure wrong"; new test | a |
| F4 Linsley without a mark in `anisotropy.py` and its contract | minor | read; the module docstring is the text of `--help` | follow-up for all three places: the contract is out of scope and the module docstring changes output text | c |
| F5 places read are incomplete | minor | the pages printed while reading, compared page by page with the texts | fixed: Sommers and Billoir and Deligny were read whole, so `full-text` stays and all sections are listed. S07 has version v1, the NTRS title search is in `searches`. S04: Sec. 3.1 is listed as unread except its end; Sec. 5 and Appendix A were listed as read but only their starts were, which is corrected too | b |
| F6 a_10 of the weaker quadrupole; tilt; "no open copy" | minor | recomputed: 0.0525 linear fit, 0.053 likelihood; tilt of 50 and 60 degrees: 0.056 and 0.049 with -2 ln(lambda) 520 and 591 | fixed in the log and the CHANGELOG | a, c |
| F7 three broken variants survive | minor | the three variants run against the new tests | fixed: all three are caught, and three more | a |

## Re-review of `e10947f11`

0 critical, 0 major apart from F1, 2 minor. F2 to F7 are resolved. Fixed by the coordinator, without another review.

| Finding | Disposition |
| --- | --- |
| R1 the log gives an inference (the 5% is a_10) as the paper's words | fixed: the paper does not name the quantity |
| R2 the growth of the errors is attached to the joint fit, not to fixing L | fixed: two sentences, the same number of bytes |

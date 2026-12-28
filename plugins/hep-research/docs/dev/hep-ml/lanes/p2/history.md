# What was tried, and what failed first (lane P2)

Items 1 to 5: before review round 1. The numbers of item 2 are in `studies/first-study-result.json`, those of item 4 in
`studies/repetition-before-review-result.json` and, for the study before it, in the Git history of `studies/study-result.json`.

The tolerances are those of the card, fixed before the first run; none was changed.

1. First version (60,000 training pulses, one offset for all samples, learning rate 0.002): the dense network had a spread 0.11 to 0.18 sigma_F
   above the ideal at the upper edge (W6). Samples centred one by one and the learning rate 0.005 brought both edges to the same level.
2. Study of five seeds at commit 50a79e99b: W6 failed for 3 of 5 dense networks on white noise, 4 of 5 dense and 1 of 5 convolutional ones on
   correlated noise (0.7). A scan of the training sizes showed too few training pulses near the edge. New default: 200,000 pulses, batch 512.
3. Same study: W13 failed for 3 of 10 trainings, because 16 held-out channels can be easier than the 16 of training by chance. The example now
   holds out 200 channels, and the report gives the uncertainty from the differences between channels.
4. Study at commit 5b9ae036b: all rows pass for all ten trainings. The sizes were chosen on the seeds 1 to 5, so the study is repeated with
   the seeds 6 to 10 at the final commit: `studies/repetition-before-review-result.json`. Result at commit 7f16df8c0:
   all rows pass for all ten trainings. It also showed what the first five seeds did not: on held-out channels the width of the pull can be in the
   hundreds (seed 6), see `numbers-for-p1.md`. The card has no tolerance for that width.
5. A broken variant that was not caught at first: the saturation level compared in double precision only. The test now converts single to double precision.
   Two variants turned out to be no errors and left the list: without the flag inputs the network loses 1% in RMS error on pulses just below the
   level and keeps its pull (the inputs are now tested directly); without centring, item 1 applies.

## Review round 1 (1 critical, 2 major, 6 minor findings)

6. C1: the template fit took the best point of a scan, and the network seemed to win on the time. The fit is now refined from the three lowest minima
   of the scan, and compared with half the step in every run; a comparison with an unconverged fit is refused. First attempts that failed: a
   refinement whose step shrank after every success stopped in narrow valleys (28 of 10,000 pulses at amplitude over noise 600, RMS error off by 5%);
   chi-squares that are equal within rounding, one pulse seen as the first or as the second, were resolved by chance and moved the RMS error by 0.6%.
   The fit now takes no second pulse where one is enough. On the reviewed commit the new tests of the time and of the convergence fail:
   RMS error of the time 9% too large at amplitude over noise 200.
7. M1: with seed 6 the pull width on held-out channels was 341 (convolutional) and 543 (dense) for all pulses and 1.6 and 1.8 without the flagged ones, with a
   coverage of 56% and 55%; the reviewer found 5.9 with the same seed on another machine, and 57%. The records now quote coverage and quantile width.
   Sigma has a lower limit, the 0.1% quantile on the training pulses. It changes no coverage by more than 0.0002 on samples like training.
8. M2, m4: the validation channels are now held out. The best epoch is then 1 to 17 of 30, the scatter over the seeds on held-out channels falls from about 0.3 to
   0.11 to 0.13, and the RMS error on the channels of training rises from 1.43 to 1.58.
9. Rows that failed in the study of ten seeds at commit 02117b6f4 (`studies/study-result.json`):
   - W21, 5 of 20 trainings: no warning for held-out channels, because the coverage (65% to 67%, uncertainty 1.4%) was within three uncertainties. The report now
     warns whenever a sample has channels that were not in training. The rule for the coverage is unchanged.
   - W13, 1 of 20 trainings (seed 6, convolutional): the RMS error on held-out channels was smaller, 1.71 (0.04) against 1.88 (0.17). The row asks for a larger one in every
     training, which 16 channels of training drawn at random cannot guarantee. On average it is larger by 0.26 (0.07), dense 0.34 (0.08). The row stands as
     failed for this training.
10. Repetition with new seeds 11 to 15 at commit 4e1cf5470 (`studies/repetition-result.json`): W13 failed for 1 of 10 trainings (seed 13, convolutional) for the same reason. W21
    failed for 1 of 10 (seed 15, convolutional): the two-pulse example gave a warning although nothing is wrong with sigma. Its coverage is 69% to 70% in general, because the errors are
    not Gaussian, and was 70.8% here, above the limit of 70.3%. The rule stays as the card has it; the text of the warning now says that a coverage above 68% can come from errors that are
    not Gaussian. All other rows passed for all 30 trainings.
11. A tuple with a star inside an index does not parse on Python 3.9; found by the module gate and changed. The studies ran before this change and that of the text.

## Review round 2 (0 critical, 2 major, 3 minor findings)

12. R2-M1: a sample with the set of training and another spread was reported as having the channels of training. The test expected this (`"wider": (True, 16)`), so the
    expectation was wrong, not only the code: the constants differ, although the random numbers behind them are the same. Corrected to (False, 0) with a warning. A channel now counts
    as seen only when set and both spreads are those of training. With a gain spread of 10% instead of 5% the coverage is 42% to 55%.
13. R2-M2: the fit of `second_delay` was refused without cause, because a second pulse fitted as absent has an arbitrary delay. Pulses below the limit derived in the card stay out of the check
    and of the errors of `second_delay`, for fit and network, and are counted. A pulse that only one of the two fits sees is still found, by its second amplitude, which is checked
    whenever the delay is a target. Study at commit 45210a10c: 0 of 60 refused, and 40 of 40 with a scan of 3 points.
14. The first broken variant without that check of the second amplitude was not caught; a test was added before the study. Then 35 of 35.
15. W13 and W21 are recorded as not met in `follow-ups.md`.

## Review round 3 (1 major, 1 minor finding)

16. R3-M1: with a probability below 1 the generator draws a delay for absent pulses too, and the errors of `second_delay` counted it. Reviewer, probability 0.5: network 1.28 and fit 1.89
    reported, 0.67 and 0.75 for the pulses that have a second pulse. Item 13 and W26 had tested only that the undetermined pulses are left out, not that the true delay exists.
    The target is now refused for a probability below 1, in training and in every test sample. The cases of round 2 with probability 0.5 and this target (W25, W26, half of
    `studies/delay-and-channels-result.json`) are therefore refusals now; their RMS errors of the delay must not be used. The tests of round 2 use probability 1 for this target.
17. The target `second_amplitude` stays allowed below probability 1. Coverage 82.2% at probability 0.5 with the targets amplitude and second_amplitude (one training of the full example,
    seed 1); the first amplitude has 73.8%. The help says why.
18. R3-m1: message and help name saturation together with a second pulse. With the reviewer's samples (level 14, seeds 100 to 103) 3 of 4 are refused with the new message, and none with the
    target amplitude only.
19. `numbers-for-p1.md`: the excess of the edge spread with 60,000 training pulses is 0.15 for both edges (0.14 was the upper edge only).

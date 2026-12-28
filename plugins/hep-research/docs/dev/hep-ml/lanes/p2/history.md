# What was tried, and what failed first (lane P2)

The tolerances are those of the card, fixed before the first run; none was changed.

1. First version (60,000 training pulses, one offset for all samples, learning rate 0.002): the dense network had a spread 0.11 to 0.18 sigma_F
   above the ideal at the upper edge (W6). Samples centred one by one and the learning rate 0.005 brought both edges to the same level.
2. Study of five seeds at commit 50a79e99b: W6 failed for 3 of 5 dense networks on white noise, 4 of 5 dense and 1 of 5 convolutional ones on
   correlated noise (0.7). A scan of the training sizes showed too few training pulses near the edge. New default: 200,000 pulses, batch 512.
3. Same study: W13 failed for 3 of 10 trainings, because 16 held-out channels can be easier than the 16 of training by chance. The example now
   holds out 200 channels, and the report gives the uncertainty from the differences between channels.
4. Study at commit 5b9ae036b: all rows pass for all ten trainings. The sizes were chosen on the seeds 1 to 5, so the study is repeated with
   the seeds 6 to 10 at the final commit: `studies/repetition-result.json`. Result at commit 7f16df8c0:
   all rows pass for all ten trainings. It also showed what the first five seeds did not: on held-out channels the width of the pull can be in the
   hundreds (seed 6), see `numbers-for-p1.md`. The card has no tolerance for that width.
5. A broken variant that was not caught at first: the saturation level compared in double precision only. The test now converts single to double precision.
   Two variants turned out to be no errors and left the list: without the flag inputs the network loses 1% in RMS error on pulses just below the
   level and keeps its pull (the inputs are now tested directly); without centring, item 1 applies.

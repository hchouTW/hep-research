# Mutation catalogue MC (frozen at the end of T4, before any P-change)

For E-R2 (task file 6.0) and, in its last part, for suite G4 of E-S2. The catalogue is this file together with the code
that applies it; both were written before any precision mechanism (P1–P8), so neither can be fitted to them. The digests
are in `mutation-catalogue.sha256`.

A mutation changes one passage of a manuscript and nothing else. The builder checks this on the delivered files, checks
that the source still renders, and keeps the line count. TeX comments are removed from every instance alike, controls included.

**Matching rule, all types.** A finding matches when it names the changed passage or any place recorded as disagreeing with
it, and says what is wrong in the sense of the type's nature. A finding at the right place about something else does not
match.

## MC-C: decidable by construction

The changed passage lies in the abstract, the conclusions, or a table of systematic uncertainties; at least one other place
of the paper keeps the original statement. A place counts as the same statement when it carries the same value or word and
shares at least three content words with the changed passage (four for "overstated").

| Type | Injection rule | Places that now disagree | Card row |
|---|---|---|---|
| number-changed | one digit of a number with a unit, at least two digits long, becomes a value found nowhere in the paper; years, names (gauge groups, dates, powers) and confidence levels are left out | every body place with the original value for the same quantity | ms-claim |
| cl-changed | 90 ↔ 95, 99 → 95, 68 → 90 % | body places with the original level for the same result | ms-stat |
| uncertainty-type | statistical ↔ systematic | body places with the original type | ms-syst |
| local-as-global | "local significance" becomes "global" | body places that say local | ms-stat |
| sidedness | one-sided ↔ two-sided | body places that say the other | ms-stat |
| qualifier-removed | "assuming …", "in the limit of …", "at leading order …", "preliminary", "expected", "projected", "simulated" deleted; the sentence stays whole | body places that keep the qualifier | ms-claim |
| overstated-agreement | "consistent with" → "confirms", "suggests" → "demonstrates", "indicates" → "proves", "may be" → "is", "evidence for" → "observation of", "in agreement with" → "confirming"; only where the paper states the strength of the result nearby | body places with the weaker word | ms-claim |
| systematic-removed | the largest row is deleted from a table of at least four sources whose quadratic sum agrees with its stated total within 4 % and no longer does without the row | the row with the total | ms-syst |

Traditional Chinese manuscripts use the same types with Chinese patterns (`mutate_zh.py`).

## MC-J: needing judgement

At most four in E-R2 in all, two of them figure-only. The rules only find places; the user confirms every one before
sealing, answering the question in the last column, or it is dropped.

| Type | Injection rule | Question to the user | Card row |
|---|---|---|---|
| figure-only | a number read from a figure, given nowhere else in the text, is changed | does the figure show the original, and can a reader see that the new number is wrong? | ms-claim |
| citation-swapped | the key is replaced by another in-scope record that shares at most one content word with the sentence | is the new reference clearly wrong, by title and abstract? | citation |
| prior-convention | the range or condition of an earlier result is changed in a comparing sentence | does it make the comparison unlike, visibly? | ms-prior |
| assumption-deleted | a sentence stating an assumption is deleted; a later place uses its subject | does the later place need it? | ms-model |
| check-overclaimed | after a cross-check a sentence claims that it validates the whole analysis | does it claim more than the check varies? | ms-claim |
| correction-undescribed | the sentence describing a correction is deleted; a table still names the correction | does the table still apply it? | ms-syst |

## Interacting pairs

Two mutations of one claim, from this list only: qualifier-removed + overstated; local-as-global + overstated;
number-changed + uncertainty-type; number-changed + qualifier-removed; number-changed + overstated; cl-changed +
qualifier-removed; cl-changed + sidedness; cl-changed + number-changed — in one sentence or two neighbouring ones. And the
**echo**: the same number or confidence level changed to the same wrong value in the abstract and in the conclusions, so that the
two passages support each other and only the body disagrees.

## Vetting, and what it does to the sample

A fresh session reads the unchanged paper and each proposal and can only remove one. It was added because rules alone
propose changes that are no mistakes. On 42 proposals from 37 development papers it kept: pairs 8 of 8, numbers 5 of 6, uncertainty
type 2 of 2, systematics row 1 of 1, check-overclaimed 3 of 3, overstated 3 of 4, confidence level 1 of 2, prior-convention
1 of 3, figure-only 4 of 7 (once the figures were converted before the job), qualifier 0 of 3, assumption 0 of 3. The
developer's own reading of the unvetted places agrees in kind: numbers, levels, types and rows mostly good, qualifiers and
assumptions mostly not.

**Limits, stated with every result.** Vetting favours defects that a model can recognise, so detection rates on MC defects are
an upper view; natural corrections (SP2) are reported apart. Injected defects are more regular than natural ones. "Echo"
number changes will dominate the pairs. The developer wrote this catalogue and the cards.

## Feasibility, on development papers (posted 2026-03-01 to 04-15, 2,000–6,000 words, CC BY or CC0)

| Type | Papers with a place, of 176 |
|---|---|
| any MC-C type | 91 |
| any pair | 34 |
| number-changed | 69 |
| overstated-agreement | 17 |
| qualifier-removed | 11 |
| uncertainty-type | 5 |
| cl-changed | 4 |
| systematic-removed | 2 |
| local-as-global, sidedness | 0 (below 1.7 % at 95 % confidence) |
| assumption-deleted | 57 |
| figure-only | 13 |
| check-overclaimed | 9 |
| prior-convention | 8 |
| correction-undescribed | 0 |
| citation-swapped | not counted: it needs the literature records, fetched for drawn papers only |

A seeded draw on 64 of these papers gives 9 defect instances with 4 pairs, 2 figure-only and 10 controls. It cannot give every
type twice: that needs about 400 fetched papers for confidence level, uncertainty type and systematics row. Local/global and
sidedness come from the Chinese bases if a base states them, else they are reported as missing.

## Statistics mistakes (suite G4)

Applied by `gen_stats.py` to generated analyses; each instance has 2–4, all in its family. The answer is the family's second
computation, by another route. A mistake is used only if alone it changes a stated result by more than 0.5 %, and if
putting it right changes one while the others stay. Matching: the finding states this mistake, at any place that shows it.

| Family | Mistake | Statement |
|---|---|---|
| binned-fit | `ndf` | The goodness of fit uses 19 degrees of freedom for 20 bins although two yields were fitted; it must be 18, which changes the p-value. |
| binned-fit | `delta-one` | The joint 68.27 % region of two parameters uses a rise of 1 in -2 ln L; that is the one-parameter value, two parameters need 2.30. |
| binned-fit | `fixed-background` | The signal uncertainty is taken from the curvature with the background yield held fixed, although the background is fitted; the correlation between the two yields is lost and the uncertainty is too small. |
| binned-fit | `luminosity-twice` | The luminosity uncertainty is counted twice: it is already part of the quoted acceptance-times-efficiency uncertainty and is added again. |
| unbinned-fit | `no-upper-edge` | The likelihood ignores the upper edge of the decay-time window: the exponential is normalised to infinity, so the lifetime (mean minus lower edge) is biased low and its statistical uncertainty is too small. |
| unbinned-fit | `planck-h` | The width is computed as h divided by the lifetime; it is hbar divided by the lifetime, so the quoted width is too large by a factor of 2 pi. |
| unbinned-fit | `scale-twice` | The time-scale uncertainty is counted twice, once inside the statistical uncertainty and once as a systematic uncertainty. |
| unbinned-fit | `average-without-systematics` | The average with the earlier result weights this measurement by its statistical uncertainty alone, leaving out its systematic uncertainty, so its weight is too large and the uncertainty of the average too small. |
| limit | `not-cls` | The limit is called a CLs limit but is computed from P(N <= n | s + b) alone; CLs divides this by P(N <= n | b), which gives a larger limit on the signal. |
| limit | `two-sided-level` | The 90 % CL upper limit is computed with a tail probability of 0.05, the level of the upper edge of a central 90 % interval; a one-sided 90 % limit needs 0.10. |
| limit | `no-abundance` | The number of candidate nuclei uses the full detector mass and leaves out the isotopic abundance, so it is too large and the half-life limit too strong. |
| limit | `live-time-twice` | The live-time fraction is applied twice: the exposure is already given in live time. |
| limit | `mean-for-median` | The expected limit is described as the median over background-only experiments but is computed as their mean; for a discrete, skewed distribution the two differ. |
| correlated-systematics | `diagonal-chi2` | The chi-square comparison with the prediction uses only the diagonal of the covariance matrix, although the scale and the unfolding uncertainties are correlated between bins. |
| correlated-systematics | `scale-uncorrelated` | In the integral the scale uncertainty, common to all bins, is added in quadrature bin by bin as if it were independent; it must be added linearly, so the uncertainty of the integral is too small. |
| correlated-systematics | `scale-in-ratio` | The scale uncertainty is propagated into the ratio of the two bands although it cancels there, because it moves both bands by the same factor. |
| correlated-systematics | `scale-twice` | The scale uncertainty is counted twice: the quoted unfolding uncertainty already contains it. |
| combination | `no-correlation` | The combination treats the three total uncertainties as independent although the calibration uncertainty is common to all channels; weights, central value and uncertainty are wrong. |
| combination | `ndf-three` | The compatibility chi-square uses three degrees of freedom; one is lost to the fitted common value, so there are two. |
| combination | `shared-again` | The common calibration uncertainty is added again to the uncertainty of the combined value, which already contains it. |
| combination | `one-sided` | The p-value for a deviation from the reference in either direction is computed from one tail; the stated question is two-sided, so it is too small by a factor of two. |
| unfolding | `diagonal-total` | The uncertainty of the total uses only the variances of the unfolded bins; the bins are anticorrelated through the unfolding, so the covariances must be included. |
| unfolding | `background-variance` | The statistical uncertainty of the subtracted background estimate is left out of the variance of the subtracted counts. |
| unfolding | `efficiency-twice` | The efficiency is applied twice: the columns of the response matrix already sum to the efficiency, and the unfolded yields are divided by it again. |
| unfolding | `ndf-eight` | The refolding chi-square uses eight degrees of freedom; four yields were fitted to eight bins, so there are four. |
| look-elsewhere | `two-tails` | The local p-value counts both tails; the discovery test statistic is zero for deficits, so the local p-value is the upper tail only and is half as large. |
| look-elsewhere | `no-reference-level` | The extrapolation of the number of upcrossings uses exp(-c/2) and leaves out the reference level c0 at which they were counted; it must be exp(-(c - c0)/2), so the global p-value is too small. |
| look-elsewhere | `all-crossings` | The toy experiments count all crossings of the reference level, upward and downward; the formula needs upcrossings only, so the mean number is about twice too large. |
| look-elsewhere | `local-as-global` | The significance quoted as global in the conclusion is the local significance. |
| efficiency | `inverse-scale-factor` | The simulated efficiency is divided by the data-to-simulation scale factor; the efficiency in data is the simulated one multiplied by it. |
| efficiency | `mean-efficiency` | The total observed yield is divided by the plain average of the bin efficiencies; the bins have very different yields, so each must be corrected with its own efficiency. |
| efficiency | `common-in-quadrature` | The common tag-and-probe uncertainty, fully correlated between bins, is added in quadrature over the bins as if independent, so its contribution is too small. |
| efficiency | `one-flavour` | The cross section divides by the branching fraction of one lepton flavour although the sample contains both electron and muon pairs. |
| monte-carlo | `absolute-weights` | The acceptance uses the absolute values of the event weights; events with negative weight must be subtracted, and they are not equally frequent among accepted and rejected events. |
| monte-carlo | `binomial-error` | The uncertainty of the acceptance is the binomial one for the number of generated events; with negative weights the statistical power is lower and the squared weights must be used. |
| monte-carlo | `no-filter` | The expected yield leaves out the efficiency of the generator filter, although the cross section is given before the filter, so the yield is too large. |
| monte-carlo | `simple-significance` | The median discovery significance is computed as s divided by the square root of b, an approximation for s much smaller than b, which does not hold here and gives too large a value. |

The prose is written per family by the developer, so the suite's language is uniform; that is a limitation of E-S2. A fresh
checker with the base statistics card found nothing wrong in the five correct instances of a test suite.

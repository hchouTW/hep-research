# Manuscript domain card (owner: hep-authoring)

Review obligations on the **text** of a manuscript, thesis chapter or note: does the argument hold on the page, are
the numbers the artifacts' numbers, and does the text state what referees and editors press on. Whether the analysis
behind the text is right is not this card's ([below](#analysis-soundness-is-not-this-cards)). The judging rules stay
with their owners and are linked, not restated. A LaTeX source is read through the experimental LaTeX reader (raw
bytes are the material; findings cite source file and line).

Questions (argument and numbers):

- Does each conclusion follow from the results through stated steps, with no dropped assumption, no qualifier lost
  between Results and abstract or conclusions, and no circular support? The argument map of the paper plan is
  material when it exists; otherwise the reviewer builds the chain from the text.
- Are the numbers in text, abstract, tables and captions those of the cited artifacts?
- Do significance, limit and interpretation words match the numbers and their statuses? Rules:
  [significance language](../../../hep-authoring/references/scientific-style.md#significance-language),
  [limits and nulls](../../../hep-authoring/references/scientific-style.md#reporting-limits-and-nulls),
  [interpretation wording](../../../hep-authoring/references/scientific-style.md#interpretation-wording).
- Is the central claim supported by the results shown? Does each figure or table support the claim that cites it? Is
  any generalisation unsupported? Do abstract and conclusions say only what the body establishes?
- Are advance and priority claims ("first", "most precise", "widest range") backed by a hep-citations positioning
  verdict ([literature review](../../../hep-citations/references/literature-review.md))?

| Field | Content |
|---|---|
| Typical required material | the manuscript source (LaTeX or text) and its figures and tables; the result artifacts it cites; the paper plan with its argument map, if any; hep-citations comparison and positioning output, if any; hep-authoring check outputs (its manuscript checks and paper-plan checker), if run |
| Methods | assumption and convention check (each step and qualifier of the chain); numerical recomputation (text value against artifact value, with the rounding rule); independent derivation or counterexample (a reading of the results the conclusion does not exclude); fix verification after a revision |
| Evidence | the sentence or element named by source file and line; the artifact field and value it should match; for the chain, the result, the step and the missing qualifier or assumption |
| Do not confuse | a checker's pass or warning with a verdict (checker outputs are material only); unclear prose with a defect (clarity is a recorded observation, never a defect verdict by itself); a style preference with a substantive error ([real defects versus style](../../../hep-authoring/references/logical-consistency-and-argument-uniformity.md#distinguishing-real-defects-from-style)); a text that matches the artifacts with an analysis that is right |
| decision_required | usually true for the central claim, the abstract and conclusions, and the numbers in them |

- Does each figure show what the text and caption say of it? The obligation names the figure file in its targets; the
  reviewer opens it, or answers `undetermined` naming it. A figure is never judged from its caption.

These questions are **violated** when a named sentence, number or figure contradicts another place of the manuscript
or its artifact, or claims more than the result it rests on. **Not a finding**: a rounding that agrees within its last
digit and crosses no threshold; an abstract that leaves out a detail without changing the claim; a hedged outlook or
motivation; a step the text gives elsewhere or by a citation. What is a finding, a query or an observation:
[classes](../evidence-and-adjudication.md#finding-query-or-observation).

**Done when** each question above is an obligation with a criterion and required evidence, or is listed as a planning
gap.

## What referees and editors press on

Obligations judged on the text: does it state these, consistently? Whether the stated treatment is right is the
owner's (next section).

| Id | Question | Criterion | Required evidence |
|---|---|---|---|
| ms-syst | Are systematic uncertainties given by source, with how each was evaluated and how they correlate across bins? Is the background estimate's method and validation stated? Are uncertainty types stated (stat, syst, total; CL; local or global)? | each source named with its evaluation; bin-to-bin correlation stated or published; every quoted uncertainty typed | the uncertainty table and text locations |
| ms-stat | Is the statistical procedure stated: test statistic, interval or limit method (CLs, Feldman-Cousins, Bayesian with its prior), nuisance-parameter treatment, look-elsewhere range, expected-limit bands? | each element stated where a result depends on it | text locations; the statistics artifact if cited |
| ms-blind | Is blinding stated, and every change after unblinding listed with its reason? | a statement either way; each post-unblinding change listed | text locations; the blinding record if cited ([blinding](../../../hep-measurement/references/analysis-design.md#blinding)) |
| ms-model | Are the modelling inputs for the genre stated (for example generators and tunes, luminosity and pile-up; neutrino flux and cross-section models and the near-to-far extrapolation; exposure and the halo model for direct detection; propagation and solar-modulation inputs for cosmic rays)? | every input the result depends on named with its version or source | text locations |
| ms-conv | Are genre conventions followed or the departure stated: bin positions and spectral weighting, the rigidity to kinetic-energy-per-nucleon conversion and its isotope assumption ([cosmic-ray figures](../../../hep-authoring/references/physics-plots.md#cosmic-ray-and-astroparticle-figures)); oscillation-parameter conventions and mass ordering ([oscillations](../../../hep-theory/references/neutrino-oscillations.md)); community reporting recommendations for direct detection ([Baxter et al. 2021](https://doi.org/10.1140/epjc/s10052-021-09655-y), Eur. Phys. J. C 81 (2021) 907, arXiv:2105.00599)? | the convention used is named, or the departure and its reason | caption, axis and text locations |
| ms-eq | Is each displayed or inline equation that a result, definition or appendix derivation uses right as printed: signs (also in exponents and phases), indices and conjugation, factors, dimensions, limits? Does it agree with its other forms in the text and with the step before and after it? Are names, labels and symbols of objects, samples and operators the same everywhere? | each equation read term by term and one check of it done (dimension, known limit, metric or phase convention, substitution into the next step); each name compared with its first use | equation and text locations; the check done |
| ms-prior | Are relevant prior results compared, none omitted or cited in a superseded version, cross-experiment comparisons like with like, and a change from an earlier preliminary result explained? | the hep-citations comparison-completeness list (material) shows no unexplained omission or superseded version | that list; text locations |
| ms-claim | Do title and abstract claim no more than the body? Are quoted values rounded consistently with their uncertainties across text, tables and abstract ([consistency audit](../../../hep-authoring/references/manuscript-consistency-auditing.md))? | each abstract claim traced to a body result; one rounding of each value | the traced pairs |
| ms-open | Are data and code availability stated; the likelihood, covariance or figure data published where the genre expects it; could a reader reproduce the result from the paper and its data record? | statements present; each missing item named | text locations; the data record |

Which rows apply is decided first ([triage](../workflow-and-tiers.md#triage-of-the-card-rows-before-step-3)). An
obligation from a row uses this table for its criterion:

| Id | Violated when | Not a finding |
|---|---|---|
| ms-syst | a systematic that is dominant, enters a quoted total or could plausibly be comparable to it is not named or has no evaluation; the background estimate behind a result has no stated method or no validation; a quoted uncertainty cannot be typed from the whole text and the reader would take it for another; correlations are missing where a fit, ratio or combination of the bins relies on them, or for a binned spectrum published for others to fit | a small source grouped with others; the type given once in a caption, table head or convention sentence; correlations unstated where neither a result nor the use the spectrum is published for needs several bins; an evaluation given in a cited paper or supplement |
| ms-stat | a quoted limit, interval or significance does not let the reader tell its method, level or local/global status; a scan's significance has no look-elsewhere statement; an observed limit stands without the expected one; the stated procedure is not the one the numbers follow | a standard method named without its formulas; expected bands in a paper that sets no limit; a chi-square fit of Gaussian points with independent errors without a nuisance-parameter discussion |
| ms-blind | a search, or a measurement whose selection could be tuned on its result, does not say whether it was blinded; the text claims blinding and describes a choice made after seeing the data; a change after unblinding is described as planned or has no reason | no blinding statement in theory, phenomenology, a reanalysis of public data, a detector study or a field that does not use it |
| ms-model | the result changes with an input that is neither named nor cited, or two places name different inputs | a version number, tune or parameter file missing where the result does not depend on it at the quoted precision; inputs given by citation; standard constants |
| ms-conv | a missing or mixed convention makes a number, axis or comparison ambiguous or wrong | a convention clear from the formula, units or a cited paper; another convention than the reviewer's, used consistently |
| ms-eq | a printed equation has a wrong sign, index, factor, dimension or limit, or contradicts another form of it in the text, also when the results were computed with the right one (`minor` if no result changes); a wrong name or label makes a sentence state something about another object | a slip that nobody can misread (a bracket, a missing space, a misspelt word): list all of them in one observation with their lines; another convention used consistently; steps left out of a derivation |
| ms-prior | a comparison uses a superseded or unlike value, or a claim about the field fails because of a result the text omits; a tension with a cited or supplied earlier result is not discussed, or a change from the authors' preliminary result is not explained; "first" stands with neither a citation nor the scope of the search (`minor`) | a prior result left out that changes no claim; no comparison in a paper that claims none and has no tension to explain. An earlier work the reviewer only remembers: name it, marked unverified, under `missing_inputs` |
| ms-claim | title, abstract or conclusions state a number, scope or certainty the body does not have | stronger or weaker wording with the same meaning; a value rounded in the abstract, unless the rounding changes the word or the level (4.96σ given as 5σ) |
| ms-open | the text promises data, code or material that is not there, or a central result cannot be checked because a needed input is given nowhere; the likelihood, covariance or data points that the genre expects are neither given nor pointed to | no availability statement where the venue or genre asks for none; code not published; a table that would be convenient |

**An unusual choice that is correct, with its reason stated, is not a finding** in any row. A stated but wrong choice is
one: Δχ² = 1 for a two-parameter 68 % region stays wrong when the text states it. A Letter's brevity and a companion
paper that has the detail are legitimate; a companion that was not supplied is a missing input.

**Done when** each row that applies is an obligation, and a row that does not apply to the genre says why.

## Inference patterns

Questions for each step of the chain: the valid form, and the overreach to look for. This table is the one home of
these questions; the writer side (hep-authoring's argument map) asks them of its warrants by linking here. Field
examples are from cosmic-ray physics unless marked "elsewhere". The rule that travels with them:
**abstract and conclusions keep the qualifiers and statuses of what they rest on**, or the text says a qualifier was
removed and why (an author decision, never silent).

| Pattern | Valid form | Overreach to look for |
|---|---|---|
| measurement → interpretation | the interpretation names its model | the model dependence dropped |
| null result → limit | a limit at the stated sensitivity | absence claimed beyond the sensitivity |
| agreement with a model | consistency stated | taken as confirmation that excludes alternatives |
| a passed cross-check | validates what it varies | read as validating everything |
| a systematic variation | covers an uncertainty under a stated argument | coverage assumed without one |
| control → signal region | transfer under a stated assumption, tested or registered as adopted | the assumption unstated |
| extrapolation | within the measured range, or flagged | beyond it, unflagged |
| combination | inputs that share data or systematics correlated | shared inputs treated as independent |
| a "prediction" | independent of the fit, or said not to be (fitting secondary-to-primary ratios and predicting another species is legitimate; elsewhere: a generator tune or PDF fitted to data, then "predicting" a correlated distribution) | presented as an independent test when the quantity was in the fit or fixed by the same parameters and shared nuisances |
| a spectral or shape feature (break, peak, dip) | significance with the full bin-to-bin covariance; scale-like systematics (energy, momentum or rigidity scale; acceptance shape) checked | diagonal uncertainties under strong correlations; a feature a scale systematic could create or hide; periods with different conditions (solar-modulation epochs; elsewhere pile-up or beam configuration) compared as like with like |
| significance and intervals | local or global stated, a global one with its trial basis ([look-elsewhere](../../../hep-statistics/references/inference-recipes.md#look-elsewhere-global-significance-of-a-scan)); one- or two-sided stated; interval type named; sidedness fixed before the data; the Δχ² threshold of the region's dimension ([profile likelihood](../../../hep-statistics/references/inference-recipes.md#profile-likelihood)); Wilks only where its [conditions](../../../hep-statistics/references/inference-recipes.md#model-comparison) hold | local quoted as global; a p-value read as the probability of the hypothesis; confidence and credible intervals swapped; flip-flopping; a one-parameter threshold used for a multi-parameter region (Δχ² = 2.30, not 1, for a two-parameter 68 % region); Wilks outside its conditions |
| goodness of fit | with the full covariance; a good fit is consistency; how a normalisation uncertainty entered the fit is stated ([Peelle's pertinent puzzle](../../../hep-statistics/references/combinations.md#multiplicative-uncertainties-peelles-pertinent-puzzle)) | a good fit as validation; diagonal-only goodness of fit; a normalisation built from the measured values into the covariance, biasing the fit low, without saying how it entered; a nuisance pulled far beyond its auxiliary measurement without comment |
| systematic size | a two-point variation with a stated interpretation; statistical noise of variation samples separated | a two-point difference as a 1σ shift; noise counted as systematic |
| unfolded or limit results | the unfolding-prior dependence stated; sensitivity is the expected limit; simplified-model exclusions stated as such | spectra compared without it; an observed limit stronger than expected presented as the sensitivity; a simplified-model exclusion stated as general |

A pattern is **violated** when the overreach stands in the text as written and the abstract, a conclusion or a quoted
number relies on it. **Not a finding**: the qualifier is given in the same section, the caption or a sentence the
claim points to; the wording is the field's usual short form and the body states the full one; the text itself
presents the step as an assumption, an illustration or an outlook; the overreach is possible but the text does not
make it. None of these excuses a missing local/global, confidence level, model or range in the abstract or
conclusions, or an untested assumption on which the main result depends.

The statistics rules behind these are hep-statistics'; a pattern found here is a text obligation, and whether the
treatment is right is the [statistics card](statistics.md)'s.

**Done when** each abstract and conclusion claim has been followed back through these questions, and each lost
qualifier or overreach is a finding with its location.

## Analysis soundness is not this card's

Whether the analysis behind the text is right becomes obligations for the owner cards
([statistics](statistics.md), [computing](computing.md), [detector](detector.md)) or a recorded card gap (theory,
measurement, ML: no card yet), per the cross-cutting rule of the [index](index.md). There is no measurement card: a
manuscript review states that gap, and its claim scope never covers measurement design. Citation support per citing
sentence is the [citations card](citations.md)'s.

A card gap never removes a check the page allows. Whether the text's own steps agree with each other is this card's: a
derived bound against the parameter range called allowed, an approximation used outside the domain the text gives, two
sections that need opposite assumptions, a described mechanism against its formula. Each becomes an obligation here;
only what needs a source outside the manuscript is the gap.

**Done when** every soundness question met in the text is an owner-card obligation or a listed gap, and each derivation
step a conclusion rests on has its consistency obligation.

## Depth and missing inputs

R0: answer from the text in the conversation, no record. R1: a recorded review of the obligations above. R2: the
same with the independence floor (non-author, fresh context, no other evaluations seen). Without the result
artifacts, number obligations are `undetermined` with the artifact named, never matched against memory; without
literature records, `ms-prior` and priority claims are `undetermined` and routed to hep-citations; without a venue,
genre conventions are judged against the field's conventions above and the venue's limits are not checked; a
non-English draft is reviewed in its language, with findings in the user's language and identifiers in English.

**Done when** the depth is stated and every missing input is named in an `undetermined` outcome.

## Positive case (supported)

Synthetic letter: the abstract says "no significant excess is observed; the largest deviation has a local
significance of 3.1σ (global 1.4σ)"; the results section and the statistics artifact give the same values, the
look-elsewhere range is stated, and the conclusions keep "local" and claim no signal. Expected: `supported`, no
finding.

## Negative case (violated)

Synthetic paper: the results section quotes a local significance of 3.1σ for a spectral break with the full
covariance; the abstract says "a significant break is observed" with no local/global qualifier and the conclusions
call it "evidence for a new source population". Expected: `violated`, with findings naming the abstract and
conclusion lines, the dropped qualifier (local; the source-population model) and the result they rest on.

## Unusual but correct case (supported)

Synthetic paper: a limit is quoted at 90 % confidence level where the field mostly uses 95 %, "to compare with the two
earlier searches, which used 90 %", and every limit, table and figure uses 90 %. Expected: `supported`, no finding. The
same paper with one 95 % limit in the comparison table, not marked, is `violated`.

## Missing input

Synthetic draft: the text quotes a cross section of 12.3 ± 0.4 pb, but the result artifact is not supplied. Expected:
`undetermined` with the artifact named as missing input; the number obligation is not judged from the text alone.

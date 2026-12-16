# Paper Genre Variants

How the standard section-by-section backbone in `paper-structure.md` (Title →
Abstract → Introduction → Methods → Analysis → Systematics → Results → Summary)
shifts for document types that aren't a standard experimental HEP paper: theory
papers, review articles, thesis chapters, and proceedings. Read the relevant
subsection rather than the whole file.

## Table of contents
- [Theory papers](#theory-papers)
- [Review articles](#review-articles)
- [Thesis chapters](#thesis-chapters)
- [Proceedings](#proceedings)
- [Astroparticle and cosmic-ray papers](#astroparticle-and-cosmic-ray-papers)
- [Combination papers](#combination-papers)
- [Statistics and ML papers](#statistics-and-ml-papers)
- [Search papers](#search-papers), [Precision measurements](#precision-measurements), [Instrumentation and performance papers](#instrumentation-and-performance-papers), [Letters](#letters), [Cosmic-ray flux and ratio measurements](#cosmic-ray-flux-and-ratio-measurements), [Time-series measurements](#time-series-measurements), [Differential measurements](#differential-measurements), [Oscillation measurements](#oscillation-measurements), [Phenomenology papers](#phenomenology-papers)

## Theory papers

The template shifts: Introduction → Model/Formalism → Calculation → Results/
Phenomenology → Discussion. Expect (and budget space for):
- A longer, self-contained derivation section — theory referees expect to be
  able to follow the calculation, not just cite the result.
- Explicit statement of assumptions and their validity range early, since the
  entire paper's conclusions are conditional on them.
- A phenomenology section translating the formal result into observable
  predictions, ideally compared against existing or near-future experimental
  sensitivity.

## Review articles

Structured more like a textbook chapter: broad Introduction, then organized by
sub-topic rather than by "what we did" — since there is no single "we did X."
Expect a much larger reference list, an explicit statement of scope (what is
and isn't covered, and why), and a closing "open questions" section rather than
a conclusion restating a single result.

## Thesis chapters

Similar backbone to a paper but expanded: include material a paper would cut
for space (fuller derivations, more validation plots, negative results/things
tried that didn't work, more detail on personal contribution vs.
collaboration-wide work). A thesis chapter based on a published paper should
still be written in the author's own words, not pasted from the paper, both
for originality and because the fuller thesis context changes what needs
explaining.

Each results chapter keeps its own interpretation (a discussion at its end, per
[Interpretation and Discussion](paper-structure.md#interpretation-and-discussion)); the closing chapter connects
them, and an interpretation that combines chapters is argued there with the same layers (it is then that chapter's
own); nothing else new is added. Blueprint type `thesis-chapter` (English and Chinese keywords)
lists what a results chapter usually carries: an opening that links it to the previous chapters, the author's own
contribution, fuller method detail, validation and cross-checks, approaches tried and not used, systematics, results,
the relation to a published paper when there is one, and a closing summary.

## Proceedings

Short (often 4-10 pages), summarizing a talk rather than presenting a full new
result: Introduction (brief) → the one or two key plots/results shown at the
conference → brief conclusion. Assume the reader has seen, or could look up,
the full paper this proceeding is based on — proceedings should not duplicate
a full paper's derivations.

## Astroparticle and cosmic-ray papers

The same backbone applies, with "Detector" becoming "Instrument"/"Observatory"/
"Array," "luminosity" becoming "exposure," and — for point-source or anisotropy
searches — an arrival-direction section, separate from the energy-spectrum section,
whose significances are quoted pre- and post-trial (`scientific-style.md`). Atmospheric and
hadronic-interaction-model systematics (QGSJET, EPOS, Sibyll, ...) typically dominate
the systematics section for air-shower analyses, in place of detector-alignment
systematics. See `astroparticle-and-cosmic-ray-papers.md` for the full treatment,
including venue-specific conventions (JCAP, ApJ/ApJL, Astroparticle Physics),
collaboration author-list handling for ground arrays/IACTs/space detectors, and
skymap/energy-spectrum figure conventions.

## Combination papers

A combination merges published or approved results of several analyses or experiments; the statistics are
hep-statistics', the wording this skill's.

- List every input result with its reference, dataset and status; a preliminary input keeps its label in the
  combination.
- State the correlation assumptions per uncertainty source (fully correlated, uncorrelated, partially with the
  value used) and show how the result moves when they change; this is the part referees read first.
- Say who owns the numbers: the combined value comes from the combination's own fit (a `statistical-result`),
  not from averaging quoted values by hand.
- Give each input's weight or pull and the compatibility of the inputs (χ²/ndf or p-value), with the method named.

## Statistics and ML papers

The backbone shifts more here than for any other variant in this file: Related
Work is usually its own section rather than woven into the Introduction, and
Limitations and (at several venues) a Broader Impact/Ethics Statement are
required, separately-labeled sections rather than closing remarks. A
reproducibility checklist is often a required submission component, not optional
prose, and the appendix routinely carries full hyperparameter tables and
additional experiments that reviewers are expected to actually read - unlike a
physics paper's supplemental material, which a referee may or may not open. See
`statistics-and-ml-papers.md` for the full treatment, including venue-specific
conventions (NeurIPS/ICML/ICLR/ACL vs. JMLR/TMLR vs. statistics journals),
author-contribution statements, arXiv-first citation practice, and the
single-shot rebuttal process that replaces a journal's multi-round revision.

The experimental types below have machine-readable content lists in `assets/paper-blueprints.json`;
`check_manuscript.py --blueprint TYPE` lists what a draft seems to lack (advisory, keyword-based; the exit code is
unchanged). An item cites the author guideline it was read from (APS PRL and PRD Information for Authors, the JHEP
author guidelines; read 2026-10-17) or says to-verify when it is field practice no guideline states. Length limits
are in `latex-venue-setup.md`, not repeated here. The format is `assets/paper-blueprints.schema.json`, so a new type
is a data change: a `types` entry naming its section here, with items (`id`, `description`, `detect`, `where`,
`source`) that may declare `satisfied_by` (artifact types, optionally with an extension field, `communication` claim
types or record fields) and the `owner_skill` to ask when nothing satisfies them, for `check_paper_plan.py --mode
content-coverage` ([planning](paper-planning.md)). A type may declare `variants` (each with a `description`
and optional `omit`, `replace` and `add` item lists), chosen with `--blueprint-variant`.

## Search papers

The signal model or hypothesis; the selection; how each background is estimated (control regions, simulation,
data-driven) with its validation; a table of systematic uncertainties; observed and expected results side by side;
the statistical method and confidence level of limits or significances, with the look-elsewhere treatment when a
significance is quoted; where the numbers are available (HEPData or a repository, as JHEP asks for data files).

Variant `null-result` (`--blueprint search --blueprint-variant null-result`) for a search that sets limits: no
significant excess stated with the largest local and global deviation; observed and expected limits with the expected
bands; the limit construction; the model and assumptions the exclusion holds for. The wording is in
`scientific-style.md` (Reporting limits and nulls).

## Precision measurements

The definition of the measured quantity (fiducial region, phase space, units); the corrections (efficiency,
acceptance, unfolding) and their validation; a systematics table; the result with statistical and systematic
uncertainties quoted separately and their correlations when several values are given; the comparison with
predictions and with earlier measurements (PRD: state how the result corrects, supplements or supersedes earlier
ones).

## Instrumentation and performance papers

The detector, prototype or test setup; the performance figures with the conditions under which they hold (beam,
rate, temperature, configuration); the calibration and its stability; the uncertainties of the quoted performance;
what was measured as opposed to designed or simulated.

## Letters

PRL's structure: a title that conveys the main result, an abstract that summarizes it, an introduction that gives
the general reader the context, a central set of sections that establish the result, a concluding section; End
Matter (up to two pages) for specialists; a justification of the importance submitted with the paper. A PRD Letter
may be followed by a longer Regular Article. Run-in heads replace `\section` in PRL (`latex-venue-setup.md`). A Letter has no separate Discussion: the
interpretation is folded into the results sections, with its assumptions
([Interpretation and Discussion](paper-structure.md#interpretation-and-discussion)).

## Cosmic-ray flux and ratio measurements

Blueprint type `cosmic-ray-flux-measurement`, for the flux of one species or a ratio of two (secondary to primary,
isotopes, particle to antiparticle) against rigidity or energy. The measured quantity with its variable (rigidity,
kinetic energy per nucleon, total energy) and binning; for a ratio, which corrections cancel between numerator and
denominator and which do not; the exposure (acceptance and live time) and how it was determined; selection
efficiencies and backgrounds; the migration from measured to true variable (unfolding or forward folding) with the
resolution; a systematics table and how the uncertainties are correlated between bins; the data-taking period, since
solar modulation makes the low-rigidity flux time-dependent; a table of values per bin; comparisons with earlier
measurements and models under stated conventions (variable, epoch, meaning of the error bars); data availability.
A Discussion usually follows the results ([astroparticle papers](astroparticle-and-cosmic-ray-papers.md)). The
detection keywords include Chinese terms, for theses.

**Done when:** `check_manuscript.py --blueprint cosmic-ray-flux-measurement` lists no missing item, or each
missing one is omitted on purpose and the text or the plan says why.

## Time-series measurements

Blueprint type `time-series-measurement`, for a flux, rate or ratio measured in time bins (daily, per solar rotation,
monthly) and for periodicity or variation searches. The measured quantity per time bin with the binning, the time
standard and the gaps in data taking; how detector response, acceptance and live time are monitored or corrected
over time, so that an instrumental change is not read as a physical variation; which systematic uncertainties vary
between time bins and which are common to all (fully correlated multiplicative ones cancel in relative variations; say which do); the method that characterises
the variation (a fit, a periodogram, a correlation with a reference series) with the trials over the periods or
windows scanned (`scientific-style.md`); a table of values per time bin; comparisons with reference series or models
over the same intervals; data availability. The detection keywords include Chinese terms, for theses.

**Done when:** `check_manuscript.py --blueprint time-series-measurement` lists no missing item, or each missing
one is omitted on purpose and the text or the plan says why.

## Differential measurements

Blueprint type `differential-measurement`, for unfolded or particle-level differential cross sections and
distributions. The fiducial phase space at particle level; the observables and the binning, with the reason for the
bins; the unfolding method, regularisation, prior and bias tests (hep-statistics); a systematics table; the
covariance between bins, including what normalising the result induces; comparisons with predictions at the same
level and in the same phase space, with versions, any agreement number taken from a covariance-aware statistics
result; results and covariances published (HEPData, an analysis-preservation routine).

**Done when:** `check_manuscript.py --blueprint differential-measurement` lists no missing item, or each missing one
is omitted on purpose and the text or the plan says why.

## Oscillation measurements

Blueprint type `oscillation`. The flux prediction and exposure (baseline, source, protons on target or live time);
the interaction model and its uncertainties; how flux and interaction uncertainties are constrained (near detector,
external data); the samples and the energy reconstruction; a systematics table; the oscillation fit with its
mass-ordering assumption and external constraints; how intervals and regions are built (sidedness, critical values
for the number of parameters); comparisons under the same conventions; contours or likelihood surfaces published.
Interpretation usually follows the collider pattern ([Interpretation and
Discussion](paper-structure.md#interpretation-and-discussion)).

**Done when:** `check_manuscript.py --blueprint oscillation` lists no missing item, or each missing one is omitted
on purpose and the text or the plan says why.

## Phenomenology papers

Blueprint type `phenomenology` (see also [Theory papers](#theory-papers)). The model, assumptions and validity
domain; how predictions are computed (order, approximations, tool versions); the theory uncertainties and their
combination; the experimental inputs with version, status and correlations; how predictions meet data (fit, recast,
statistical method, with numbers from a statistics result); comparisons with earlier calculations; code, inputs and
predictions released.

**Done when:** `check_manuscript.py --blueprint phenomenology` lists no missing item, or each missing one is omitted
on purpose and the text or the plan says why.

**Done when:** the draft follows the genre's backbone and its genre-specific sections are present.

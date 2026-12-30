# Resonance searches

Purpose: search a binned spectrum for a localized excess (a resonance of unknown mass and width) or for a signal that
interferes with the background, and quote a local and a global significance or the allowed couplings without the two
classic errors: a global p from a local asymptotic formula, and a test or interval that assumes one sign of an
interfering coupling. Tool: `resonance_search.py` (skill script; needs NumPy and SciPy), with the commands in the
[command reference](core-stats-commands.md#resonance-searches-resonance_searchpy). Every result is `[General method]`.

## Contents

1. [Choosing the method](#choosing-the-method)
2. [The Davies problem](#the-davies-problem)
3. [Signal plus interference](#signal-plus-interference)
4. [Positivity and symmetry](#positivity-and-symmetry)
5. [What the tool does not do](#what-the-tool-does-not-do)

## Choosing the method

- No signal model, only a smooth known background: `bumphunter` (Choudalakis 2011, arXiv:1101.0390). It is
  model-independent in shape and has no closed-form global p: the toys are the result.
- A signal shape known up to mass and width: `scan`. The template q0 is more powerful than the window statistic when
  the shape is right. Template grids must be finer than the template correlation length (`grid-resolution`), or the
  scan misses peaks and the look-elsewhere expansion is biased.
- Signal templates simulated at a few masses only: `scan` with `morph` references; the morphing closure is part of
  the result (`morph-closure`). Closure needs a reference left out of the interpolation: with fewer than three
  reference masses the run is incomplete (`closure-point-available`). Vertical morphing between references whose
  mass step is large compared with the width gives two-peaked templates; closure is what detects this.
- A signal that interferes with the background (a coupling g entering as g^2 in the signal and g in the interference):
  `interference-test` and `interference-interval`. The background here is known up to normalization nuisances
  (Gaussian-constrained, with the HistFactory code-4 response: exponential beyond one width, a polynomial inside,
  not linear in theta); a background with a free shape belongs in a full model (`template_fit.py`,
  `background_functions.py`).

The background model itself (function choice, spurious signal) is a separate decision: [choice of background
function](nuisance-modeling.md#choice-of-background-function), [nonparametric backgrounds](nonparametric-background.md).

## The Davies problem

Under the background-only hypothesis the mass and width of a resonance do not exist (they are not identifiable when
the amplitude is zero), so the maximum of the local statistic over the scan does not follow chi2 with more degrees of
freedom (Davies 1987). The global p must come from background-only toys of the whole scan, or from an expansion whose
coefficients are measured on such toys: the upcrossing expansion of Gross and Vitells (2010, arXiv:1005.1891) for one
dimension, the Euler-characteristic expansion of Vitells and Gross (2011, arXiv:1105.4355) for a mass x width scan.
The tool always runs the toys and reports the expansion beside them. The expansion is the headline only when all of
these hold: it agrees with the toys at the highest level they resolve (`lee-toy-check`), it is in its domain (global p
at most 0.1, `lee-domain`), the grid resolves the field (`grid-resolution`), and the toys reach the observed maximum
fewer than 10 times. Otherwise the toy fraction is the headline. Quote the local significance at the best point and
the global one, with the scan range; a trials factor is global / local.

## Signal plus interference

With nu_k = b_k + g^2 S_k + g I_k the sign of g is physical (it sets the sign of the interference) and both signs must
be allowed in the fit and in the test of g = 0. The local null distribution of q = 2 (NLL(g = 0) - NLL_min) depends on
the regime:

- interference dominant (S negligible near g = 0): chi2_1 in the limit; the tool reports kappa = 3 sigma_g^2 /
  sigma_h (dominant at or below 0.05 [Proposal]) but reads no p-value from it, because how small kappa must be is not
  studied;
- I_k / S_k = r constant in every bin: the expectation depends on g only through h = g^2 + r g >= -r^2 / 4, a
  bounded Gaussian problem in h. With d = h_min / sigma_h (h_min the bound, sigma_h = (sum S^2 / b)^(-1/2))
  P(q > u) = 2 Phi(-sqrt u) for u <= d^2 and Phi(-sqrt u) + Phi(-(u + d^2) / (2 d)) above: between 1/2 chi2_0 +
  1/2 chi2_1 (d = 0, weak interference) and chi2_1 (large d);
- different S and I shapes: no closed form, and chi2_1 is not conservative (the null can exceed it).

The tool computes the asymptotic p only for a constant ratio (`--asymptotic`), routes the rest to toys, and gives
the global p over several masses or widths from the same toys only. A constant-ratio search with weak interference
quoted with chi2_1 overstates the p-value by up to a factor 2 at u = 4; the reverse error (half chi2_1 with different
shapes) understates it.

Intervals: the profile-likelihood ratio in g is two-sided and the allowed set can be two disjoint branches, one per
sign of g. `interference-interval` reports the branches (Feldman-Cousins ordering, or CLs run separately on each
sign, both scans starting at g = 0); never quote the hull of the branches as one interval, and never a symmetric
Wald interval in g. Branches are split at every g interval that is not tested (positivity, see below). The tool gives the outermost
accepted grid values (`allowed_branches`) and, beyond them, the next grid values that were rejected
(`allowed_branches_outer`, stopped at `g_range` and at intervals not tested). The true end lies between the two, apart
from the toy error, so use a step that is small against the precision you quote. An outer end at an
interval that is not tested is a limit of the grid, not a rejection: with a nuisance, the allowed region can continue
into it. An unresolved CLs value does not
bound a branch: the outer end goes on to the next rejected value, and the outer ranges of two branches can then
overlap. Versions 0.82.0 to 0.84.0 put the outer end half a step out, where the true end can lie beyond it. The best
fit `g_hat` always belongs to the set. When no grid value next to it is accepted, or a CLs limit excludes it, the
tool warns (`grid-too-coarse`): use more grid values, or more toys when the CLs values next to `g_hat` are
unresolved, because a finer grid does not resolve them. `empty`, the branches and the outer values then miss the
part around `g_hat`. An accepted region around another minimum between two grid values can still be missed without a
warning. A CLs value that the toys do not resolve (no background-only toy reaches the observed statistic) makes the
run incomplete; add toys. A CLs value whose toy MC range contains alpha is flagged (`cls-mc-resolved`). With two
branches on one side of g = 0 (the exact symmetry puts the partner -g - r there), a single-crossing CLs limit is not
reported for that side; read the branches. The plug-in ensemble generates every g at the nuisance values of
`--theta-gen`, not at the conditional fit of each g.

## Positivity and symmetry

For negative interference the expectation b + g^2 S + g I can be negative in some bins for some g. Those points are
outside the parameter space: the likelihood is undefined there, the tool treats them as a declared bound and lists the
excluded g intervals in the ledger. If the model's declared physical region itself contains such points, the model is
wrong (the signal and interference are not a consistent squared amplitude), and the tool refuses.

The best fit can lie on this bound: with no observed event in a bin whose expectation can reach 0, the likelihood
keeps improving down to 0. This is a valid boundary minimum, not a failed fit, and the tool accepts it when the
likelihood falls neither along the bound nor away from it. A nuisance on the background or on the signal moves the
bound, so the check is made on the moving bound, not at the nominal nuisances. The ledger then lists
`boundary-minimum`: no Hessian error applies to such a fit; use the toy-based p-value or interval. The excluded g
intervals in the ledger are those at the nominal nuisances.

With a nuisance, a g excluded at the nominal nuisances can be allowed by a pull. The conditional ensembles test every
such grid value at which the fit of the nuisances on the data converges, whatever its statistic: with fixed auxiliary
values, and in CLs, a g with a large statistic can be accepted. The toys are generated at that fit, which defines these
ensembles. The row carries `excluded_at_nominal` and `theta_gen`, and `grid.untested_g` lists the g intervals that
remain. A preregistered coverage study of these grid values passed for the conditional ensembles (next section). Such a grid
value can take several times the toy time of an ordinary one.
At a g allowed at the nominal nuisances the best nuisances on the data can also lie on the moving bound. There, and at a
g next to the nominal bound, the general toy generator does not converge, and the conditional ensembles draw the toys at
the tool's own best fit. `generation.tool_fit_g` lists every g with such toys. Version 0.87.0 refused these runs.
The plug-in ensemble tests every g that its `--theta-gen` point allows. `unconditional-prior` tests none of them: its toys
draw nuisances that make the expectation negative there. The warning `excluded-g-reachable` names every grid value that
is left out, with the reason: this one, a `--theta-gen` point that does not allow it, a fit that does not converge, or no
pull within 40 prior widths that allows it, the numerical cap of the tool (the fit itself can go further). The interval may then omit allowed values.
An excluded interval that lies between two neighbouring grid values stays excluded without a warning; raise `--points`
to put values into it. Only a CLs limit whose crossing lies across such an interval, or across any other g that is not
tested, is named (`limit-across-untested-g`). Versions up to 0.87.0 tested no g beyond the nominal bound.

The likelihood can have several separate minima in g: one in each interval that positivity leaves, and pairs of
opposite sign when the signal dominates. The tool scans `g_range` in every free fit, fits each of them and takes the
deepest. Versions 0.82.0 to 0.84.0 searched near g = 0 only and could use the shallower minimum, with exit 0. Then not
only `g_hat` but also the allowed set, q and the p-values can be wrong: values that the data exclude were accepted.
Rerun such results when I/S is not constant.

Choose `g_range` from the couplings that the model allows, not as wide as possible. A minimum outside it is not seen,
but with a fixed number of grid values a wide range makes the grid step large against the width of the allowed set,
and branches are missed. Raise `--points` with the range (step well below sigma_g; at most 401 values) and heed
`grid-too-coarse`. The fits were compared with an independent minimizer up to 1e7 observed events, ranges up to +-100
and two nuisances; above 1e7 events the tool warns (`event-count-unchecked`).

Limits of the fit, none with its own warning. The scan covers the widest nuisance within 8 prior widths of its
auxiliary value, and goes further only at a g where the lowest value lies on that edge. A separate, deeper minimum
farther out can be missed with status ok; seen only where the data exclude the model (nearly constant I/S, a signal
nuisance). So check the goodness of fit, and do not use a result whose data the model does not describe. The free
fit fails when it ends above a point it evaluated; the fit at a fixed g has no such check and was up to 0.03 too
high in -ln L in rare cases. An allowed interval of g that is very narrow can make the fit fail (exit 1); choose a
`g_range` without it.

With constant r the expectation is invariant under g -> -g - r, so g and -g - r cannot be distinguished: the test of
g = 0 is also the test of g = -r and every exclusion holds for the pair.

## What the tool does not do

- No unbinned fit, no background shape fit and no signal-shape systematics beyond normalization nuisances; use a full
  model ([likelihood fitting](likelihood-fitting.md)).
- No asymptotic limit on g: limits are toy-based (Feldman-Cousins or CLs).
- No general coverage guarantee close to the positivity bound. Two preregistered studies on synthetic models passed there
  (FC and CLs): with at most one nuisance of width 1%, and with one nuisance of 1% to 20% and grid values beyond the nominal
  bound (conditional ensembles, pulls up to 3). Several nuisances, wider ones, and plug-in there are not tested.
- No complete CLs run for data far from g = 0: grid values far from the data stay `cls-unresolved` (exit 3). The
  Feldman-Cousins runs of the same study were all complete.
- No look-elsewhere correction for searches across several spectra or channels; combine the statistics in one scan
  first ([multiple testing](multiple-testing.md)).

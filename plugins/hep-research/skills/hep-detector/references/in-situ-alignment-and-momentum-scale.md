# In-Situ Alignment and Momentum Scale

Positions and orientations of tracking elements and chambers, and the momentum scale (COL, UGD; the FXT momentum
scale and the SPC rigidity scale are gaps), solved from data: track-based global fits (Millepede-II with General
Broken Lines), iterative `chi2` methods, non-track positioning, and scale references. Environments (R1 codes): COL,
FXT, SPC, UGD; GND: no tracker alignment in the arrays read, and the rigidity scale of ground arrays (geomagnetic
methods such as the Moon-shadow shift) is a gap (no source read); NUC is a gap.

The general formulation (unknowns, reference sample, residual), the solvers, unconstrained modes and convergence
are in [in-situ calibration methods](in-situ-calibration-methods.md); this page applies them. Curvature weak modes,
their charge-antisymmetric bias and the constraints against them are in
[calibration and alignment](calibration-and-alignment.md#alignment-and-weak-modes); the track model in
[tracking and vertexing](tracking-and-vertexing.md); muon chambers in [muon systems](muon-systems.md).

## Relations

| # | Relation | Label | Validity and source |
|---|---|---|---|
| 1 | `chi2(p, q) = sum_tracks sum_meas ((m_ij - f_ij(p, q_j)) / sigma_ij)^2`, then `C' dp = b'` | exact objective; linearised solve, iterated if corrections are large | arXiv:1403.2286, sec. 4, Eqs. 1-2, PDF p. 9 |
| 2 | rigid-body hit correction `x_a = x + dX - y theta_Z`, `y_a = y + dY + x theta_Z`, `z_a = z + dZ - x theta_Y + y theta_X` | approximate (first order in the rotations; rotations about the origin of the xy frame in the plane where the sensor nominally sits, `x`, `y` global hit coordinates; for a pivot off that plane, at `z_p`, add `+ (z - z_p) theta_Y` to `x_a` and `- (z - z_p) theta_X` to `y_a`, with `x`, `y` also taken relative to the pivot) | arXiv:1712.02739, sec. 5.2, Eqs. 2-4, p. 6 |
| 3 | residual in a plane `= dx + dz tan(theta)` for a horizontal shift `dx` and a vertical shift `dz` | approximate (small deviations) | arXiv:0904.2226, sec. 10.1, Fig. 27, p. 42 |
| 4 | General Broken Lines: kinks at scatterers give linear equations whose matrix solves in time linear in the number of measurements, with the full covariance along the track | exact for the linearised track model | arXiv:1201.4320, abstract and sec. 1, p. 1 |
| 5 | momentum scale double ratio `(P_range / P_fit)_data / (P_range / P_fit)_MC` | approximate (range scale known to its own systematic) | arXiv:0805.3170, sec. 2.4.1, p. 18 |
| 6 | expansion of a mechanical part `L = L_0 + k_T (T - T_0) + k_H (H - H_0)` | approximate (linear) | arXiv:1712.02739, Table 5, p. 18 |
| 7 | step halving when `chi2_next >= chi2_this - eps * abs(grad chi2) * abs(d)` | approximate (heuristic) | fixed track sample only; `eps` in [0, 1], reference 0.5, `eps = 1` never converges; arXiv:1712.02739, sec. 5.2.1, Eq. 7, pp. 7-8 |
| 8 | step halving when successive gradients give `cos(alpha) < eps`, `eps = 0.5` | approximate (heuristic) | tracks re-selected each iteration, where `chi2` cannot set the step; the source's baseline; sec. 5.2.2, Eq. 8, p. 8 |

## Track-based alignment

- **Global fit.** Millepede-II solves all alignment parameters with all track parameters eliminated (relation 1); the
  track model needs multiple scattering, which General Broken Lines provide (COL: arXiv:1403.2286 printed pages 8-9, sec. 4.1,
  PDF pp. 10-11; arXiv:1201.4320, sec. 1, p. 1). FXT telescopes prealign by correlating each plane with a reference
  plane, track with loose cuts, then run an iterative `chi2` minimisation or Millepede-II, with
  straight-line, kinked or GBL tracks (arXiv:2011.12730, secs. 3.3 and 3.5, pp. 8-9).
- **Iterative global minimisation** (SPC, no explicit frame fixing): the total `chi2` of straight tracks over rigid
  sensors (relation 2) by gradient descent, all parameters at once; each sensor term is divided by the number of
  tracks crossing that sensor (arXiv:1712.02739, sec. 5.2, Eq. 5, pp. 6-7). With a fixed sample relation 7 halves the
  step: `eps = 0` oscillates and converges more slowly than the reference `eps = 0.5`, and with `eps = 1` the step
  collapses and it does not converge (sec. 5.2.1, pp. 7-8). With tracks re-selected each iteration `chi2` cannot set
  the step, and relation 8 is the source's baseline (sec. 5.2.2, p. 8). The source fixes no frame explicitly. Started
  from zero, gradient descent never moves along exact gauge directions (the gradient is orthogonal to them) and moves
  along weak modes slowly, so a converged `chi2` does not show the modes fixed: compute the Hessian eigenvalue
  spectrum at the solution (Tool hooks; this page's reasoning). Shifting elements by their mean residuals and
  iterating instead biases the parameters, more so with each iteration (arXiv:hep-ex/0208021, sec. 1, p. 1); FXT
  telescopes use residual centring only as a prealignment (arXiv:2011.12730, sec. 3.5, p. 9).
- **Hierarchy** (SPC): planes within a module from hit residuals, then modules from track segments crossing module
  boundaries, then the instrument to the spacecraft frame (arXiv:0904.2226, secs. 10.1-10.3, pp. 41-49).
- **Data sets together.** Align all tracking components simultaneously and use several data sets at once
  (collision tracks with cosmic tracks that link distant parts), because independent internal alignments need not
  give a good overall result (arXiv:hep-ex/0208021, sec. 3, p. 7).
- **Time dependence.** Alignment moves with temperature and humidity (relation 6); repeat it per period and check
  whether a finer period improves resolution (SPC: arXiv:1712.02739, sec. 7, pp. 17-18). Per-period stability:
  [calibration and alignment](calibration-and-alignment.md#monitoring-stability-over-time).

<!-- example: experiment-specific illustration (Fermi LAT tracker, on orbit; arXiv:0904.2226, sec. 10.1, p. 44) -->
Intra-tower alignment of 576 planes stops when no parameter moves by more than 0.01 um (1 urad) between successive
iterations, typically after 100 iterations.
<!-- /example -->

## Chambers and large structures

- **Material between chambers** (COL): multiple scattering moves the track by more than the chamber resolution, so
  procedures must be insensitive to it: align nearby structures relative to one another (no extrapolation through
  material, but no link between distant frames), or align chambers to tracks from the inner tracker
  (arXiv:0911.4022, sec. 1, p. 3).
- **Non-track positioning.** Photogrammetry and in-situ sensors monitor movements and measure the degrees of
  freedom tracks barely constrain (COL; arXiv:0911.4022, sec. 1, p. 3); photogrammetry also cross-checks the
  track-based result (sec. 3.2, p. 8). In large-volume detectors (UGD) light travel times between optical modules or
  acoustic transducers position the sensors, and the shadow of the Moon checks the absolute pointing (PDG RPP 2026,
  Particle detectors for non-accelerator physics, sec. 36.3.2, p. 20); [neutrino astronomy](neutrino-astronomy.md)
  gives the detector context, not these methods.

<!-- example: experiment-specific illustration (CMS muon system, 3.8 T solenoid; arXiv:0911.4022, sec. 1, p. 3) -->
Steel layers of 20-60 cm between the muon chambers deflect muons by 3-8 mm, large next to the 100-300 um intrinsic
resolution of the chambers; hence the two track-based approaches above.
<!-- /example -->

## Momentum scale

- **Resonances and cosmic muons** (COL): the dimuon mass constraints of the J/psi and the Z, in kinematic bins,
  calibrate the scale at low and intermediate `pT`; at high momentum cosmic-ray muons give the additive
  curvature bias `kappa` (`q/pT -> q/pT + kappa`, equation 9 of the source; a multiplicative scale leaves the
  minimum at zero and is not measured this way) from the position of the minimum of the `q/pT` spectrum against
  simulation with injected biases (cosmics endpoint method) (arXiv:1206.4071, sec. 6, PDF p. 27, and sec. 6.2.2, PDF pp. 38-39;
  arXiv:1603.05598, abstract, p. 1). The extrapolation between the resonances is part of the uncertainty
  ([calibration standards](calibration-and-alignment.md#calibration-standards-and-their-pitfalls)); so is any
  extrapolation beyond the anchors used.
- **Range versus curvature** (UGD, magnetized iron): stopping muons have a momentum from range and one from
  curvature; the data-to-simulation double ratio (relation 5) tests the field map and the curvature scale, limited
  by the range systematic (detector mass, geometry, energy-loss model) (arXiv:0805.3170, sec. 2.4.1, pp. 17-18).
- **SPC rigidity scale:** a dedicated source exists but was not retrieved; no SPC method is stated here (gap).

<!-- example: experiment-specific illustration (momentum-scale precision) -->
CMS, pp at 7 TeV, 40 pb^-1: the overall muon momentum scale is measured to 0.2% with muons from Z decays
(arXiv:1206.4071, abstract). ATLAS, pp at 13 TeV, 3.2 fb^-1: the momentum scale in the central region is known to
0.05%, and to about 0.2% for low-pT muons from J/psi at |eta| > 2.2 (arXiv:1603.05598, abstract). MINOS near
detector: the range-to-curvature double ratio is about 1.01, with a 2% systematic on the range momentum
(arXiv:0805.3170, sec. 2.4.1, p. 18).
<!-- /example -->

## Methods

| Situation | Method | Preconditions | Failure modes | Environments |
|---|---|---|---|---|
| many elements, tracks with scattering | Millepede-II with GBL | track model with material; constraints on global modes | weak modes left free; linearisation with large corrections | COL, FXT |
| straight tracks with negligible scattering (SPC), or straight, kinked or GBL tracks (FXT); any number of elements | iterative global `chi2` (gradient descent in SPC; Minuit2 refits minimising the summed track `chi2` in FXT); residual iteration only as prealignment | global frame fixed (reference element or zero-mean constraints); shear and `z` scale fixed too (a second reference element, a survey, or zero-mean-shear and zero-mean-`z`-scale constraints) | global, shear, `z`-scale and weak modes left free; step-size control (relations 7, 8); bias of residual iteration | SPC, FXT |
| chambers behind absorbers | local relative alignment, or alignment to inner-tracker tracks | scattering-insensitive residuals | distant frames unlinked | COL |
| degrees of freedom tracks barely see | photogrammetry, optical or acoustic positioning | sensors installed | survey frame versus track frame | COL, UGD |
| momentum scale with a resonance | mass versus kinematics | resonance rate | extrapolation beyond the anchor | COL |
| curvature bias at high momentum | cosmics endpoint: `q/pT` minimum against simulation with injected biases | cosmic muons through the tracker | charge-ratio differences between data and simulation (normalise each charge sign separately); blind to a multiplicative scale (extrapolate it from the resonances with an uncertainty) | COL |
| momentum scale without a resonance | range versus curvature | stopping tracks; known mass and energy loss | range systematic | UGD |

One environment only: resonance scales and the cosmics endpoint are COL; range versus curvature is UGD in the
sources read.

## Distinctive but generalizable features

- **Topology:** layered planes or chambers; tracks link them, absorbers or gaps weaken the links.
- **Inverse problem:** global parameters from track residuals; degenerate along gauges and weak modes.
- **Natural objects:** hit residuals, segment mismatches, track-segment angles across module boundaries.
- **Informative residual:** residual means versus position, angle, charge sign and period.
- **Scaling:** precision per element improves as `1/sqrt(N)` with the tracks through it (scattering raises the
  per-track error) until weak modes or systematics (track model, material, time variation) limit it.
- **Conventions:** one reference element or zero mean shift and rotation fixes the global frame. With straight
  tracks a shear `dx = s z` and a `z` scale `z -> (1 + e) z` are absorbed by the slope `b` of `x = a + b z`, so they
  need a second reference element, a survey, or zero-mean-shear and zero-mean-`z`-scale constraints; a
  zero-mean-shear constraint alone leaves the `z` scale free.
- **Tails:** wrong hit association, scattering tails, interacting particles in the sample.
- **Dependence:** temperature, humidity, magnet state, time since installation.
- **Data sample:** collision, beam and cosmic tracks; field-off tracks; stopping muons (UGD); orbit tracks (SPC).
- **Transfers:** the solvers and mode reasoning transfer to any tracker; collider resonance samples do not.

## Common misconceptions and failure modes

- **Good residuals taken as a correct geometry.** Weak modes leave them unchanged.
- **Subsystems aligned one by one.** The overall result can be wrong; align together with linking data sets.
- **A momentum scale extrapolated without an uncertainty** beyond its resonance anchors.
- **Survey positions mixed with track-based ones** without relating the two frames.

## Deliverables

- The alignment parameters per element, the solver, the track model and the data sets used.
- The global gauges fixed and the weak modes constrained, with the constraint used for each.
- Per-period alignment with its stability check, and the momentum-scale anchors with the extrapolated range.

## Tool hooks

`scripts/alignment_solver.py` implements these hooks (`solve`; `inject` runs a weak-mode injection test on the
same derivatives; `example` writes a synthetic telescope input; tested on synthetic barrel, muon-chamber and telescope toys only). It takes per-hit residuals with track and element
identifiers and uncertainties, and optional constraint inputs (resonance-mass track pairs with the known mass and a
common vertex, vertex constraints, field-off or cosmic track sets); it returns per-element corrections (um, urad)
with uncertainties and the eigenvalue spectrum of the reduced matrix, or of the Hessian at the solution for solvers
that do not form one. A mode is unconstrained when its eigenvalue, taken after each parameter is divided by its
alignment tolerance (um by um, urad by urad) so that units cannot move it, is below a fraction of the largest; the
scaling and the fraction are declared before the controls run and used unchanged in the controls and in every fit
the tool reports. **Negative control:** a simulated barrel geometry with
the global gauges fixed and an injected twist (`dphi=tau*z`), fitted from residuals of collision tracks from the
nominal vertex alone (no cosmic tracks, no constraint input), with the modes expected below the threshold for that
geometry and sample listed with the threshold before the run (for a barrel: twist, sagitta, skew;
[calibration and alignment](calibration-and-alignment.md#alignment-and-weak-modes)), must return
`unconstrained-mode` naming the twist eigenvector, not corrections that absorb it; a flag on any mode outside that
declared list fails this control and both positive controls. **Positive controls:** (1) on the same input, an
injected rigid misalignment of the constrained degrees of freedom (every per-element parameter combination outside
the fixed gauges and the declared list) must return `converged`, flagged `unconstrained-mode` for modes on the
declared list only (the twist among them, still free in this residual-only input) and for none of the injected
degrees of freedom, with the pulls of the injected values (recovered minus injected, over the reported uncertainty)
of mean zero and unit width within their statistical precision; (2) with Z-mass track pairs sharing a vertex added,
the same twist, injected at no less than 5 standard deviations of its reported uncertainty, must be recovered within
2 standard deviations, with that uncertainty below the one in control (1), its eigenvalue above the threshold,
status `converged` without the twist flag, `unconstrained-mode` still flagged for every declared mode whose
eigenvalue stays below the threshold, no other mode flagged, and the constraint used reported. Statuses: `converged` or `not-converged`, with `unconstrained-mode` as a
flag on either; `converged` alone is not allowed while a mode is free. Other run statuses: `rejected` (unusable
input), `written` (`example`), `missing-dependency` (no numpy). A scale or
curvature-offset residual goes to `propagate_scale_distortion.py` ([calibration residual
propagation](calibration-residual-propagation.md)).

`scripts/momentum_scale_fit.py` implements the momentum-scale hooks (standard library only; tested on synthetic
pairs and cosmic muons only; outputs `unvalidated`, its `example` `synthetic`). Convention:
`q/pT_reco = (q/pT_true)/(1 + s) + delta`, `pT` in GeV, the scale `s` dimensionless, the sagitta bias `delta` in
1/TeV (c/TeV); to first order eq. 22 of arXiv:2007.07624 (sec. 6.1, PDF p. 27) with a scale, and
`q/pT -> q/pT + kappa` of arXiv:1206.4071 (sec. 6.2.2, eq. 9, PDF p. 39). `resonance` takes opposite-charge pairs
(`q`, `pT`, `eta`, `phi` per leg), a reference mass with its source (absolute) or a simulated sample fitted the same
way (relative: data minus simulation), and `(eta, phi)` regions; it fits `s` (common or per region) and `delta` per
region from each pair's `ln m^2` residual, the linearised form of eq. 23 iterated in place of eqs. 24-25
(arXiv:2007.07624, sec. 6.1.1, PDF pp. 28-29). The mass method sees only relative sagitta biases between regions
(same section, PDF p. 29), so the tool takes no information on the common `delta` from the pairs (it projects that
direction out of each pair's derivatives): only `--sagitta-constraint` (for example `kappa` from `cosmics`) fixes it. `cosmics` is the endpoint method: the template's `q/pT` shifted by
each `kappa` of a grid of at least five values, normalised to the data separately for each charge sign,
`chi2 = sum (d - s)^2 / s`, a parabola through the five grid points around the lowest `chi2`, the error from
`delta chi2 = 1` (arXiv:1206.4071, sec. 6.2.2, PDF p. 39); it does not measure the scale. A parabola over a range
much wider than the error is biased by the asymmetry of `chi2` (about -0.3 standard deviations at a grid step of
1.8 times the error, with no warning before 0.72.0): when the step at the minimum exceeds half the fitted error,
the tool evaluates `chi2` at nine points around the minimum with a step of 0.2 times the error and refits, at
most 4 rounds, until a round is consistent on both sides: the minimum moved by at most one step, the step is at
most half the new error, and the new error is within a factor 2 of the error that set the window. It reports the
declared-grid fit and each round in the `refinement` block (`declared_step_per_tev`, `step_fraction_max`,
`refined`; when refined `refine_fraction`, `refine_points`, `declared_fit`, `iterations`) and warns. The rule is
per fit, against that fit's own error: a grid at most half its fitted error is not refined and its numbers do not
change, but a noisy template can shrink the error until a 0.01/TeV grid is refined. When the refinement fails the
flag `coarse-kappa-grid` is set and `kappa` is not returned; the failures are a flat window (`chi2` range over the
refined points below 0.1, against 0.64 expected), no minimum among the refined points, a refined minimum outside
the declared grid, a shifted template empty on one side, no accepted round, and an accepted round whose lowest
`chi2` exceeds the declared scan's lowest by more than 1 (a local minimum away from the `chi2` minimum: on a very
coarse grid the five-point parabola can land where `chi2` is thousands and locally rough, and successive small
windows there are self-consistent), and an accepted round whose parabola predicts, at both declared points next to
its minimum, a `chi2` rise over 4 times the scanned rise (an error more than a factor 2 too small, a curvature made
by the steps a finite template leaves in `chi2`; the `refinement` block reports these ratios as `scan_check`). When
`chi2` is not smooth on the scale of a refined error (a flat or minimum-less window after the first round, or the
rise-ratio refusal: finite template entries) the remedy names a larger or exact template first, then the grid step;
for the other failures, among them no accepted round within the 4, it names the grid step first (a grid at most half
the error is used as given), then the template. A template of single entries (equal weights: all 1, or one common
weight such as a normalisation) makes `chi2` a step function of `kappa`: each entry that crosses a bin edge moves it,
and the steps add like a random walk, so on the scale of the fit points they scatter `kappa` and make the error wrong
by tens of per cent (synthetic toys, 2000 muons on a 0.01/TeV grid: pull widths 2.4 and 1.5 for templates of 10 and
50 times the data; adding the template's Poisson variance to the denominator barely helps). For such a template the
tool predicts that scatter from the template and data at the minimum (`template_step_noise`) and refuses with
`template-step-noise` when the predicted `kappa` scatter exceeds 0.3 of the error or the error's own scatter exceeds
10%. The 10% limit is strict near its edge (refused fits there can cover as well as passing ones) but looser limits
passed fits with pull widths of 1.2 to 2.2 in toys, because the prediction uses the fit's own curvature. The template
size this needs depends on how far apart the fit points are relative to the error (the predicted error scatter falls
as that spacing to the power -3/2): in 0.25/TeV bins with points about 0.35 of the error apart, more than about 1000
times the data; otherwise use an exact (expected-value) template. A weighted simulated sample (unequal weights at
random positions) has the same steps, each scaled by its entry's weight, so the step variance takes the sum of
squared weights per bin where the entry count stood (a compound Poisson process; equal weights give the same
numbers), and the same limits refuse it; `template_step_noise` then reports `weights` "unequal" and
`effective_entries`, (sum w)^2 / sum w^2, which sets the size needed (toys with two 100k templates of weights uniform in [0.5, 1.5], 2000 muons: every fit converged before the check, 1776 on a fine grid and at steps 0.1 to 1.0/TeV, with pull widths about 1.5 and 7 of them more than 3 reported errors from a dense scan, is now refused). Passing the check does not mean the error is right: with a 1M template of such weights (500 times the data) the
fits that pass have pull widths about 1.21 at steps 0.1 to 1.0/TeV against 1.04 to 1.06 for an exact template, no
better than without the check. The step model sums the inner edges only; for weights that fall with `|q/pT|` the outer
edges add about a quarter of the step variance, so the check is lenient there. Every template whose `q/pT` values lie
on one regular lattice is checked too (H-KAPPA-SL; author's decision 2026-12-01): rows on one lattice site are summed
into a cell, and each lattice site gets the variance `d_i^2 / 6` of its second difference `d_i = w_(i-1) - 2 w_i +
w_(i+1)` (empty sites weight 0). For cells filled from a random sample (a fine histogram of simulated muons, weighted
or with counts as weights, sparse or written with zeros, floors, pedestals or a smooth underlay) the sum is the cells'
compound-Poisson variance plus the density's curvature; expected-value cells leave only the curvature, so a smooth
exact template predicts a tiny scatter and passes. `template_step_noise` then reports `weights` "lattice",
`effective_entries` and `lattice` (spacing, cells, sites). Until H-KAPPA-SL lattices were not checked (two 100k
samples in 0.001/TeV cells converged with pull widths 1.55 and 1.72), and a sign-change classification used in between
to skip the check was defeated by sparse samples on floors, pedestals and smooth underlays (pull widths 2.8 to 4.9).
On the verifier's settings all such cases are now refused (1080 fits of nine underlays, none converged; of the binned
samples' 1695 previously converged fits one is accepted, 0.15 of its error from a dense scan). Exact templates keep
status, kappa and error and gain the block (1475 of 1673 previously converged fits on 25 templates, predicted kappa
scatter at most 0.02 of the error on cells of 0.025/TeV or finer); fail-closed, refused now: cells with missing or
zero cells inside the lattice (every 7th: 63 of 63), coarse cells whose curvature counts as scatter (0.05/TeV: 2 of
20; 0.1 and 0.2: all) and coarse blocks of cells (5-cell blocks on 0.025/TeV: 36 of 48), a few plain 0.025/TeV fits
through the error-scatter limit, and cuts, gaps, flat tops or boxes written into coarse exact cells; for a template of
expected values the reason names finer cells as the remedy. The lattice check assumes independent cell scatter,
so a sample smoothed (kernel or moving average), interpolated or rebinned onto a finer lattice before it is written
passed it while its chi2 kept the steps (one 100k sample at 2000 muons: pull widths 1.16 to 1.61 against 1.02 for an
exact template). Every fit that passes the model check is now also checked on chi2 itself, whatever made the template
(H-KAPPA-TA; block `chi2_roughness`): chi2 is scanned at four points per fit-point spacing over at most 12 spacings
and at most 3 fitted errors either side of the minimum (on a lattice at whole cells, so that the steps of exact cells
cancel), the variance of its second differences at the fit-point spacing is measured about a smooth polynomial and
referred to the minimum (the steps grow away from it), and its one-sided bounds at 0.1% follow from the exact
random-walk expectation and its degrees of freedom. When even the lower bound exceeds the step variance the template's
model predicts, the model is taken as not holding and the upper bound is held against the same two limits
(`template-step-noise`, the reason naming chi2; adopted with the residual gap stated, author's decision 2026-12-02).
Calibration on new seeds before judging: good random templates (a fresh 2M- or 4M-entry sample per toy, 400 and 2000
muons, grid steps 0.0125 to 0.03/TeV and refined grids) lose 1 of 1129 passing fits (0.09%, 95% interval 0.002 to
0.5%), exact lattices of 0.0005 to 0.025/TeV none of 786. Disclosed history: a first version scanned 12 spacings and
compared with the model at the minimum, which refused 2 to 32% of good random fits on grids that are not refined
(V-H-KAPPA-TA-1); before that one tightening followed a judged run (seed 9101). Judged on five smoothed, interpolated
or rebinned samples (one fresh; the others judged an earlier version or are the round-1 verifier's; 15 variants, three
grids, 2000 muons): 80 to 83% of the previously converged fits are refused (76 to 83% on the round-2 verifier's own
fresh samples); of the kept, 0 to 3 per sample lie more than 3 reported errors from a dense scan (2 to 14 at the
parent) and 4 to 47 more than 3 errors from the truth (up to about a fifth of the kept fits, depending on the sample).
Residual gap: the check sees noise on the scale of the fit-point spacing (0.2 of the error after a refinement), so
smoothing longer than that is seen only in part and the detectable length shrinks with the error: kept fits have pull
widths 1.17 to 2.6 at 2000 muons (a 0.02/TeV Gaussian kernel: nearly all kept, 1.17 to 1.23), at 20000 muons three
quarters of the fits are kept (pull widths 1.05 to 2.5), and rows off a lattice keep about half their fits at 0.01/TeV
jitter and nearly all at 0.02/TeV or more. Exact templates newly refused (fail-closed): cells coarse for the
resolution (0.05/TeV cells; 0.025/TeV cells with a 0.05/TeV resolution), lattices whose sites lie on the bin edges (no
q/pT = 0 site: 2 to 35% of their fits), hard cuts and holes inside the template. The sign of an undetected smoothing
is an `effective_entries` far above the sample's own (sum w)^2 / sum w^2. Write the raw cells of a sample,
never a smoothed
or interpolated version. An exact
lattice written with pT to 5 to 8 significant digits, or with cells of two widths, is not recognised and is refused as
random entries (write pT at full precision on one regular lattice). Known bias of the method (not corrected; the
statistic
is the source's): with an exact template, 2000 muons, 0.25/TeV bins and a fine grid, pulls lean away from zero, mean
-0.071 and -0.052 at `kappa` = -0.2/TeV, -0.004 and +0.002 at 0, and +0.065 and +0.054 at +0.2 (two independent
implementations, 4000 toys per point each, each +- 0.016). Most of it is the error's dependence on `kappa` (0.034/TeV
at 0 against 0.029 at +-0.2, so a pull divided by the error at the fitted `kappa` leans outward by about 0.03); a
shift of `kappa` itself is not established (0.0005 to 0.0011/TeV outward, each +- 0.0005: 0.02 to 0.04 standard
deviations). Below the 0.02 c/TeV the source assigns from its pseudo-experiments (arXiv:1206.4071, sec. 6.2.2, PDF p.
39); other samples and binnings can differ.
Modes follow the rule above, with tolerances for `s` and `delta` and the eigenvalue fraction declared before the
run. **Negative controls:** (1) pairs of equal leg `pT` with an injected common `delta` and no constraint must return
`unconstrained-mode` naming `global-sagitta` and no `delta` value, and a flag on the scale fails the control; with
the constraint the same input is `converged` with `delta` recovered; (2) cosmics with only a scale injected give
`kappa` compatible with zero and the scale not measured; (3) a data charge ratio of 1.3 against a template of 1.0
gives `kappa` compatible with zero, while one common normalisation is biased. Statuses: `converged` or
`not-converged`, with the flags `unconstrained-mode`, `low-counts` (regions below `--n-min`, named and left
unfitted; in `cosmics` a charge sign below `--n-min`, named, and `kappa` not fitted, since the endpoint needs both
signs), `minimum-at-grid-edge`, `coarse-kappa-grid` (`cosmics`: grid step above half the error and the
refinement failed), `no-lineshape-correction` (absolute mode without a peak offset from simulation:
the fitted peak is not the pole mass, arXiv:1206.4071, sec. 6.1.1, footnote 2, PDF p. 30) and `extrapolated`
(`--apply-range` beyond the anchors' `pT` range); `rejected` (unusable input) and `written` (`example`). The
`propagate` block holds the `scale` and `inverse-offset` arguments of `propagate_scale_distortion.py` (`delta` in
1/GeV there).

## Environment coverage

| Technique | COL | FXT | SPC | UGD | GND | NUC |
|---|---|---|---|---|---|---|
| global track fit (Millepede-II, GBL) | arxiv_1403.2286, arxiv_1201.4320, arxiv_hep-ex_0208021 | arxiv_2011.12730 (test beam) | gap | gap | gap: no tracker alignment in the arrays read | gap |
| iterative `chi2` alignment | gap | arxiv_2011.12730 (test beam) | arxiv_1712.02739 (gradient descent); arxiv_0904.2226 (iterated per-plane residual fits as the final alignment, the residual iteration this page calls biased) | gap | gap: no tracker alignment in the arrays read | gap |
| chamber and large-structure alignment | arxiv_0911.4022 | gap | gap | pdg_2026_particle-detectors-for-non-accelerator-physics | gap | gap |
| momentum scale | arxiv_1206.4071, arxiv_1603.05598 | gap | gap (source not retrieved) | arxiv_0805.3170 | gap (geomagnetic methods such as the Moon-shadow shift; no source read) | gap |

## Citations

Full entries are in the hep-detector [bibliography](detector-principles-bibliography.md) and its split files (section
"In-situ calibration and alignment"). Page numbers are PDF page indices of the version read (printed folios can
differ). Sources: arXiv:1403.2286v2, arXiv:1201.4320v1, arXiv:2011.12730v2, arXiv:1712.02739v2, arXiv:0904.2226v1,
arXiv:hep-ex/0208021v1 (preprint), arXiv:0911.4022v2, arXiv:1206.4071v2, arXiv:1603.05598v2, arXiv:0805.3170v2, arXiv:2007.07624v2; PDG
RPP 2026, Particle detectors for non-accelerator physics (rev. March 2026,
<https://pdg.lbl.gov/2026/reviews/rpp2026-rev-particle-detectors-non-accel.pdf>, read 2026-11-29; PDF pages equal its folios).

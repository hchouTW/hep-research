#!/usr/bin/env python3
"""Muon momentum-scale fit: a multiplicative scale and per-region sagitta (curvature-offset) biases from dimuon
resonance pairs, and the curvature offset from the cosmics endpoint method (the Tool hooks of
<plugin root>/skills/hep-detector/references/in-situ-alignment-and-momentum-scale.md).

Convention (written into every report): q/pT_reco = (q/pT_true) / (1 + s) + delta, pT in GeV, q = +1 or -1. s is
the momentum scale (dimensionless); delta is the sagitta bias, an additive offset of the signed curvature, reported in
1/TeV (c/TeV) and given in 1/GeV in the propagate block. To first order this is p' = p (1 + q pT delta)^-1 of
arXiv:2007.07624 (sec. 6.1, eq. 22) with a scale added, and q/pT -> q/pT + kappa of arXiv:1206.4071 (sec. 6.2.2,
eq. 9) with delta = kappa. The correction applied to a measured leg is pT_corr = pT / ((1 + s)(1 - q pT delta)).

Subcommands:
  resonance PAIRS.csv  (--reference-mass M --mass-source TEXT [--peak-offset DM SOURCE] | --reference-sample SIM.csv)
          --scale-tolerance T --sagitta-tolerance T_TEV --threshold-fraction F
          [--eta-edges ...] [--phi-edges ...] [--scale-per-region] [--peak-window LO HI] [--n-min N]
          [--sagitta-constraint VALUE ERROR SOURCE] [--stop-fraction F] [--max-iterations N]
          [--apply-range LO HI] [--covariance] [--out FILE] [--status LABEL]
      PAIRS.csv: one opposite-charge pair per row, columns q1, pt1, eta1, phi1, q2, pt2, eta2, phi2 and optional
      weight (lines starting with # are comments). Each leg falls in an (eta, phi) region (edges as given; one region
      by default). Parameters: the scale s (one, or one per region with --scale-per-region) and delta_r per region.
      Each pair gives the residual f = ln m^2(corrected legs) - ln M_t^2 (muon mass included); Gauss-Newton steps
      on sum w f^2 until every update is below --stop-fraction (default 0.01) of its uncertainty, at most
      --max-iterations (default 50); the per-pair linearised form is eq. 23 of arXiv:2007.07624 and the iteration
      replaces its eqs. 24-25. The pair scatter sets the variance: sigma^2 = sum w f^2 / (sum w - n_parameters).
      Absolute mode: M_t = M + DM. Without --peak-offset the fitted quantity (the mean of ln m^2 over the pairs) is
      not the pole mass (the lineshape and the resolution shift the reconstructed peak, arXiv:1206.4071 sec. 6.1.1
      footnote 2): flag no-lineshape-correction. estimator_mass_gev (exp of half the mean ln m^2 before any
      correction) is reported so that a run on simulation gives DM = estimator_mass_gev - M.
      Relative mode: the reference sample (simulation, same columns) is fitted with the same model and the same
      target (its own estimator mass); the reported parameters are data minus reference, covariance the sum. The
      reference's common sagitta is zero by definition (its geometry is the reference).
      Common sagitta: the tool takes no common-sagitta information from the pairs: it projects the uniform
      direction (every delta_r equal) out of each pair's derivatives. With legs of equal true pT the common bias
      cancels in the mass, and any regression on reconstructed leg-pT asymmetries would measure it only through
      resolution (errors in variables). The source states the method is only sensitive to relative sagitta biases
      (arXiv:2007.07624 sec. 6.1.1, PDF p. 29). The uniform direction comes
      only from --sagitta-constraint (a Gaussian term on the mean of delta_r over the fitted regions, in 1/TeV, for
      example the kappa of the cosmics subcommand); without it the mode is flagged unconstrained-mode, named
      global-sagitta, and every delta_r is reported relative to it.
      Modes: every parameter is divided by its declared tolerance (s by --scale-tolerance, delta by
      --sagitta-tolerance in 1/TeV) so that units cannot move the spectrum; an eigenvector of the scaled Fisher
      matrix whose eigenvalue is below --threshold-fraction times the largest is an unconstrained mode. Free modes
      are projected out of the steps and the covariance; a parameter whose unit vector lies at least 3/4
      (NULL_FRACTION) in the free subspace is reported with value null ("measured": false).
      Low counts: a region with fewer than --n-min legs (default 50, written out) is flagged low-counts, named and
      left unfitted (pairs with a leg in it are dropped, repeated until stable).
  cosmics DATA.csv --template SIM.csv --edges E0 ... En --kappa-grid K1 ... Km [--n-min N] [--apply-range LO HI]
          [--out FILE] [--status LABEL]
      Columns q, pt and optional weight (one muon per row). Endpoint method of arXiv:1206.4071 sec. 6.2.2: the
      template's q/pT (1/TeV) is shifted by each kappa of the grid (at least 5 values, 1/TeV), histogrammed in
      --edges (1/TeV, 0 must be an edge), normalised to the data separately for q/pT < 0 and q/pT > 0, and
      chi2 = sum (d - s)^2 / s over bins with s > 0; a parabola is fitted to the grid point of lowest chi2 and its
      two neighbours on each side (five points) and its minimum is kappa, with the error from delta chi2 = 1. The
      lowest chi2 on the first or last grid point, or a parabola without a minimum inside the grid, gives
      minimum-at-grid-edge and not-converged. Grid step (G-KAPPA): when the largest step among the five points
      exceeds STEP_FRACTION_MAX (0.5) of that error, a parabola over so wide a range is biased by the chi2's
      asymmetry (-0.3 sigma at a step of 1.8 sigma), so chi2 is evaluated at REFINE_POINTS (9) points centred on the
      minimum with a step of REFINE_FRACTION (0.2) of the error, and the parabola refitted, until the step is at
      most 0.5 of the new error, the minimum moved by at most one step and the new error is within a factor
      ERR_AGREEMENT (2) of the error that set the window (at most REFINE_ITERATIONS, 4, rounds);
      kappa, its error and "parabola" then come from the refined points, a warning says so, and "method" adds it. A
      declared grid already at most 0.5 of the error is not refined: its numbers are those of earlier releases.
      The rule is per fit, against that fit's own error: a noisy template can make a 0.01 grid coarse.
      When the refinement fails (a flat window, chi2 range over the refined points below FLAT_DCHI2 = 0.1 against 0.64
      expected; a refined parabola without a minimum; a refined minimum outside the declared grid; a shifted template
      empty on one side; no accepted round; or an accepted round whose lowest chi2 exceeds the declared scan's lowest by
      more than SCAN_DCHI2 = 1, a local minimum away from the chi2 minimum, or whose parabola over-predicts the scanned
      chi2 rise at both declared points next to its minimum by more than RISE_RATIO_MAX = 4, an error more than a factor
      2 too small; block "scan_check") the flag coarse-kappa-grid is set, named in "reasons" with a remedy that leads
      with the template when chi2 is not smooth on the error scale (a flat or minimum-less window after the first round,
      or the rise-ratio refusal) and with the grid step otherwise (also when no round was accepted), and kappa is not
      returned (not-converged). Output block "refinement": declared_step_per_tev, step_fraction_max, refined (bool);
      when refined also refine_fraction, refine_points, declared_fit (kappa, error and parabola of the declared grid)
      and iterations (step_per_tev, scan, parabola, kappa and error of each round). "scan" stays the declared grid. The
      endpoint is blind to a multiplicative scale: scale is reported as not measured. Low counts: a charge sign with
      fewer than --n-min data muons inside the edges (default 50) is flagged low-counts and named, and it is left
      unfitted; the endpoint needs both signs, so kappa is not fitted (not-converged, no scan).
      Template entries (H-KAPPA2, G-KAPPA-TEMPLATE-WEIGHT): shifting a template of single entries moves them
      across the bin edges one by one, so chi2 is a step function of kappa whose steps add like a random walk; on
      the scale of the fit points they make the curvature, hence the error, wrong by tens of per cent and scatter
      kappa (templates of single entries, a fresh one per toy: at 2000 data muons on a 0.01/TeV grid, pull widths
      2.4 and 1.5 at 10 and 50 times the data; at 400 muons on a 0.022/TeV grid, 1.26 at 250 times and about 1.2
      at 1000 times, and wider on a 0.01/TeV grid (verifier V-H-KAPPA2-1: 2.13 and 1.61); adding the template's
      Poisson variance to the chi2 denominator moves 2.4 to 2.3 and 1.54 to 1.52). For a template of equal weights
      (all 1, or any one common value such as a normalisation: still single entries) the tool predicts this
      scatter for the final fit points (_step_noise on the entries per bin: D, the variance of the steps per
      1/TeV, from the template and data at kappa; then the variances of the parabola's minimum and curvature),
      reports it in "template_step_noise" (common_weight, d_per_tev, kappa_sd_per_tev, error_sd_fraction and the
      two limits) and refuses the fit (flag template-step-noise, not-converged, kappa not returned) when the
      predicted kappa scatter exceeds STEP_NOISE_KAPPA_MAX (0.3) of the error or the error's relative scatter
      exceeds STEP_NOISE_ERROR_MAX (0.1). Why 0.1: an error scattered by a fraction e widens the pulls by about
      1.5 e^2 if the scatter were independent of the fit, but the prediction uses the fit's own curvature, so fits
      whose error is too small look quieter and pass more easily; on the verifier's toys (fresh templates, 300
      each) a limit of 0.18 passed fits with pull widths 1.22 to 2.2 where the exact template gives 0.98 to 1.14
      (2000 muons x 250; 400 x 250, 1000 and 4000), while at 0.1 the passing fits were closer to it (2000 x 1000:
      1.15 against 1.08; 400 x 1000 on a 0.022 grid: 1.36 against 1.16, so 0.1 is not loose either); near the
      limit refused fits can be as good as passing ones (2000 x 250 on a 0.015 grid: 294 of 299 refused, width
      1.02 against 0.98). The template size needed depends on the spacing of the fit points relative to the error
      (the predicted error scatter falls as that spacing to the power -3/2): in 0.25/TeV bins, on fit points about
      0.35 of the error apart, more than about 1000 times the data. A template of unequal weights (H-KAPPA-WR,
      V-H-KAPPA2-2) is checked the same way; on one regular q/pT lattice (_lattice_spacing) the cell variances come
      from the cells' second differences (_lattice_cells, below). Off a lattice it is a weighted sample with randomly
      placed entries: each
      crossing moves chi2 by its entry's weight times the jump, so D takes the sum of squared weights per bin where
      the entry count stood (compound Poisson; equal weights give the formula above), and the same limits refuse
      the fit; "template_step_noise" then holds weights "unequal" and effective_entries, (sum w)^2 / sum w^2. Before
      this check, two 100k templates of weights uniform in [0.5, 1.5] (verifier, 300 toys each) gave pull widths 1.54
      and 1.52 on a 0.01/TeV grid, and at steps 0.1 to 1.0/TeV 7 of 1193 converged fits lay more than 3 reported
      errors from a dense scan and 39 had an error below half of it; with it, all 1776 such converged fits on the
      same toys are refused (H-KAPPA-WR study: same templates, 300 toys each), while 3300 exact-template and 1650
      unit-weight fits gave reports identical to the parent's at that follow-up. The model D matched the variance of
      chi2 increments over 0.001/TeV steps within 10% on 96 templates (weights unit, uniform [0.5, 1.5], 0.2 x Exp(1)
      and {0.2, 1.8}; 10 to 250 times 2000 muons), where the sum of weights or the entry count would be off by up to a
      factor 2.7; those weights do not depend on q/pT. Model limit: D sums the inner edges only, but entries
      crossing the two outer edges also step chi2; for weights falling with |q/pT| (e.g. 1/(0.2 + |q/pT|)) the outer
      edges carry about a quarter of D, so the predicted D is 0.67 to 0.74 of the measured one and the check is
      lenient there (verifier V-H-KAPPA-WR; for position-independent weights the outer edges add 1 to 3%). Passing
      the check does not mean the error is right: with a 1M template of uniform [0.5, 1.5] weights (500 times 2000
      muons, 150 toys) the fits that pass have pull widths 1.21 +- 0.07 (unit) and 1.22 +- 0.07 (verifier,
      independent template) at steps 0.1 to 1.0/TeV and 0.86 +- 0.15 (17 fits) and 1.20 +- 0.17 (25 fits) on a
      0.01/TeV grid, against 1.04 to 1.06 for the exact template: not better covered than all fits without the check
      (1.10 to 1.15), the own-curvature weakness of the error-scatter limit. Lattices (H-KAPPA-SL; author's decision
      2026-12-01: every lattice is checked): a template whose q/pT lie on one regular lattice, as cells (rows on one
      site summed), is checked with each lattice site's variance d_i^2 / 6, d_i = w_(i-1) - 2 w_i + w_(i+1) (empty
      sites weight 0): for cells filled from a random sample E[d_i^2] = v_(i-1) + 4 v_i + v_(i+1) + c_i^2, so the sum
      is the cells' compound-Poisson variance (the entries' squared weights) whatever the weights plus the density's
      curvature c_i; expected-value cells leave only the curvature, so a smooth exact template predicts a tiny scatter
      and passes. "template_step_noise" then holds weights "lattice", effective_entries ((sum w)^2 over the summed
      variances) and "lattice" (spacing_per_tev, cells, sites). Until H-KAPPA-SL a lattice was taken as exact and not
      checked (V-H-KAPPA-WR-1: the verifier's two 100k samples in 0.001/TeV cells converged with pull widths 1.55 and
      1.72, bypassing also the check of unit weights); a classification by sign changes of d, used in between to skip
      the check, was defeated by sparse samples written as full histograms on zero, floor, pedestal or smooth
      underlays (V-H-KAPPA-SL-1, -6, -7: toy pull widths 2.8 to 4.9). Now, on the verifier's settings (2000 muons, a
      0.01/TeV grid and steps 0.1 to 1.0), all those cases are refused: 1080 fits of nine underlays (zero, floor,
      pedestal, jittered and alternating floors, linear and Gaussian pedestals, the sample plus an exact shape of 1%
      and 100% of its weight; 40 toys each) give no converged fit; of the two binned samples all 875 and 819 of 820
      fits that converged at f425532a5 are refused, the one accepted 0.15 of its error from a dense scan. The cells' D
      equals that of the same sample as rows within 2%. Exact templates: of 1673 fits that converged at f425532a5 on
      25 exact templates (spacings 0.0005 to 0.25/TeV, shuffled, split rows, scaled, two resolutions, constant
      pedestals, a flat top, floored tails, block-constant cells), 1475 on 22 templates keep status, kappa and error
      and gain only the block (predicted kappa scatter at most 0.017 of the error on cells of 0.01/TeV or finer, 0.02
      on 0.025; on 0.025/TeV cells a few fits are refused through the error-scatter limit, verifier V-H-KAPPA-SL-11: 6
      of 458); fail-closed, refused now: cells with every 7th cell missing or written as 0 (63 of 63; the missing
      cells count as scatter of their full weight), coarse cells where d includes the curvature (0.05/TeV: 2 of 20;
      0.1 and 0.2: 2 of 2 each), coarse blocks (5-cell blocks on 0.025/TeV: 36 of 48), and cuts, gaps, flat tops or
      boxes written into coarse exact cells (verifier: a cut or gaps on 0.005/TeV 4 of 4 and 2 of 11; a flat top or
      box on 0.025/TeV 6 of 17 and 15 of 19); the reason then names finer cells as the remedy for a template of
      expected values. Model limits as for random entries (outer edges; curvature adds to the variance, conservative).
      Measured on chi2 (H-KAPPA-TA, issue H-KAPPA-TEMPLATE-AGNOSTIC, V-H-KAPPA-SL-10; author's decision 2026-12-02:
      adopt and state the residual gap): d^2 / 6 assumes independent cell scatter, so a sample smoothed (1-2-1,
      moving-average or Gaussian kernels), interpolated or rebinned from coarser cells onto a finer lattice before it
      is written passed the check while its chi2 kept the random walk (verifier: one 100k sample on 0.001/TeV cells,
      2000 muons, 150 toys: pull widths 1.16 to 1.61 against 1.02 for an exact template). Every fit that passes the
      model check is therefore also checked on chi2 itself, whatever made the template (_chi2_roughness; block
      "chi2_roughness"): chi2 at ROUGH_SUBSTEPS (4) points per fit-point spacing L over kappa +- min(ROUGH_HALF_LAGS
      (12) L, ROUGH_HALF_ERRORS (3) errors) (on a lattice the points a whole number of cells apart, so that the
      deterministic steps of exact cells cancel; at least ROUGH_MIN_DOF residuals), second differences at lag L, a
      polynomial of degree ROUGH_DEGREE (6) removed; their mean square over its exact expectation for a unit random
      walk measures the walk's variance over the window, which is referred to the minimum with the shape of a walk
      whose step variance follows the template's weight (window_over_minimum; the steps grow with the data-template
      mismatch away from the minimum, V-H-KAPPA-TA-1); Satterthwaite degrees of freedom and one-sided bounds at
      ROUGH_Z (3.09, 0.1%). When the lower bound exceeds the model's D (model_excluded), the upper bound is propagated
      like D and the same two limits refuse the fit (template-step-noise, the reason naming chi2); otherwise the
      model's verdict stands. Calibration, fixed before judging: pure random walks (d unbiased within 1%, the bound
      exceeded in 0.10 to 0.25%); good random templates, a fresh one per toy (2M unit or 4M weighted entries in
      0.0005/TeV cells, 400 and 2000 muons, grid steps 0.0125 to 0.03/TeV, mostly not refined, and refined 0.1/TeV
      grids; new seeds): 1 of 1129 fits that pass the model refused (0.09%, 95% interval 0.002 to 0.5%; per
      configuration 0 of 229, 1 of 289, 0 of 261, 0 of 350); exact lattices of 0.0005 to 0.025/TeV: 0 of 786 (and 0 of
      1964 in the first study). History, disclosed: the first version scanned +-12 L and compared the window with the
      model's D at the minimum; on non-refined grids that refused 2 to 32% of good random fits (V-H-KAPPA-TA-1), hence
      the 3-error limit and the reference to the minimum; before that, a rule refusing on the lower bound's scatter
      was tightened to the model exclusion after a judged run (seed 9101). Judged (fresh: seed 9301 and the
      calibration seeds; not fresh: 9201 judged the previous version, 9101 the first rule, and 9001, 9003 (unit
      weights), the 20000-muon and the jitter sets are the round-1 verifier's configurations, whose results with the
      previous version were known; 15 smoothed, interpolated or rebinned variants, grids 0.01, 0.1 and 0.3/TeV, 2000
      muons): 1157 of 1446, 1264 of 1519, 2993 of 3634, 1249 of 1540 and, unit weights (seed 9003), 1738 of 2170
      previously converged fits refused; 17 to 20% kept (verifier V-H-KAPPA-TA round 2, own fresh samples: 76 to 83%
      refused); kept fits more than 3 reported errors from a dense scan 0, 0, 3, 1 and 2 (6, 7, 14, 3 and 2 at the
      parent), and more than 3 errors from the truth 4, 20, 22, 12 and 47 (the dense scan shares the template; the
      share depends on the sample, up to about a fifth of the kept fits: 17 of 90 on the verifier's own-law sample).
      Residual gap: the measurement sees noise on the scale of the fit-point spacing, 0.2 of the fitted error after a
      refinement, so smoothing longer than that is seen only in part and the detectable smoothing length shrinks with
      the error: kept fits have pull widths 1.17 to 2.6 at 2000 muons (a 0.02/TeV Gaussian kernel 1.17 to 1.23, nearly
      all kept); at 20000 muons 435 of 581 are kept (pull widths 1.05 to 2.5); rows off a lattice keep about half
      their fits at 0.01/TeV jitter and nearly all at 0.02/TeV or more (pull widths 1.5 to 1.6; 400 muons). Exact
      templates newly refused (fail-closed): cells coarse for the resolution (0.05/TeV cells: 1 of 46; 0.025/TeV cells
      with a 0.05/TeV resolution: 20 of 32), lattices whose sites lie on the bin edges (no q/pT = 0 site; 0.005, 0.01
      and 0.025/TeV: 2 of 90, 13 of 64, 9 of 26), a hard cut (|q/pT| < 4.6 on 0.005/TeV cells: 14 of 15, pull width
      6.3 before) and a 0.1/TeV hole (38 of 98, pull widths 1.6 to 2.3 before). The sign of an undetected smoothing
      remains an effective_entries far above the sample's own (sum w)^2 / sum w^2. Fail-closed: an exact lattice
      written with pT to 5 to 8 significant digits, or with cells of two widths, is not one regular lattice
      (LATTICE_TOLERANCE, 1% of the spacing) and is refused as random entries; write pT at full precision (9 or more
      digits) on one regular lattice.
      Known bias (H-KAPPA2, G-KAPPA-METHOD-BIAS; not corrected, the statistic is the source's): with an exact
      template, 2000 muons, 0.25/TeV bins and a fine grid, pulls lean away from zero: mean -0.071 and -0.052 at
      kappa = -0.2/TeV, -0.004 and +0.002 at 0, +0.065 and +0.054 at +0.2 (two independent implementations, 4000
      toys each per point, each +- 0.016). Most of it comes from the error's dependence on kappa (0.034/TeV at 0,
      0.029 at +-0.2: a pull divided by the error at the fitted kappa leans outward by about -d(error)/d(kappa) =
      0.03); a shift of kappa itself is not established: -0.0011 +- 0.0005 and +0.0009 +- 0.0005/TeV in one study,
      +-0.0005 +- 0.0005/TeV in the other (0.02 to 0.04 sigma outward). A Poisson likelihood ratio on the same
      toys moves kappa by 0.001 to 0.016 sigma (paired, Pearson minus Poisson 0.018 +- 0.0015 sigma in the second
      study). The source assigns 0.02 c/TeV from its pseudo-experiments (arXiv:1206.4071 sec. 6.2.2); other
      samples and binnings can differ.
  example --out FILE [--seed S] [--pairs N]
      write a seeded SYNTHETIC resonance-pair CSV (Z-like pairs with equal leg pT, injected s and two eta regions
      with opposite delta; truth in its comment lines); status written.

Statuses (a set: "status" plus "flags", together in "status_set"): converged or not-converged, with the flags
unconstrained-mode (naming the mode), low-counts (naming the regions or charge signs), minimum-at-grid-edge,
coarse-kappa-grid (cosmics: the grid step exceeds half the error and the refinement failed; kappa not returned),
template-step-noise (cosmics: a template of equal weights, of unequal weights off a lattice, or a lattice whose cells
scatter, too small for chi2 to be smooth on the fit's scale, or any template whose chi2 is measured rougher than
its model allows and too rough for the limits; kappa not returned),
no-lineshape-correction, extrapolated (--apply-range outside the pT range of the anchors used). converged alone is
never reported while a mode is free. rejected: unusable input (exit 2, nothing written); written: example.
Exit codes: 0 converged or written, 1 not-converged, 2 rejected.
Labels (contracts/validate.py STICKY_STATUSES, NOT_OBSERVED_STATUSES, UPGRADED; core/status.py, imported): every
input CSV contributes labels from "# status_label: ...", "# status_labels: ...", "# status: ..." comments (":" or
"=", case-insensitive keys), a comment whose first word is SYNTHETIC or ASIMOV, and status_label, status_labels or
status columns. Tokens split on commas, semicolons and whitespace, case-insensitive. A status_label(s) token must be a
core.status artifact label; a status token is an artifact label or a core run status, which carries
core.status.artifact_labels(status, ()) and is rejected when that is None. The sticky labels survive into stdout and
--out (status_label first of failed, synthetic, asimov, preliminary, user-supplied, unvalidated; status_labels all;
not_observed true for synthetic or asimov). --status (default None) is added, never replaces them; an upgrading
--status (observed, validated-in-scope) is rejected when a sticky label is carried. An input's own non-sticky label
is never adopted. No output of this tool has been compared with a qualifying momentum-scale dataset: results are
unvalidated (synthetic for the shipped example). The scale and the common sagitta go to propagate_scale_distortion.py
(modes scale and inverse-offset; the "propagate" block holds the arguments).

Run: python3 <plugin root>/skills/hep-detector/scripts/momentum_scale_fit.py example --out pairs.csv
     python3 <plugin root>/skills/hep-detector/scripts/momentum_scale_fit.py resonance pairs.csv \\
         --reference-mass 91.1876 --mass-source "PDG" --eta-edges -2.5 0 2.5 --scale-tolerance 1e-4 \\
         --sagitta-tolerance 0.05 --threshold-fraction 1e-4 --sagitta-constraint 0 0.1 "cosmics fit"
Standard library only.
"""
if __name__ == "__main__":  # hep-research interpreter guard (tests/tools/test_python_compat.py)
    import sys as _sys
    from pathlib import Path as _Path
    _sys.dont_write_bytecode = True
    _root = str(_Path(__file__).resolve().parents[3])
    if _root not in _sys.path:
        _sys.path.insert(0, _root)
    try:
        from core.interpreter_guard import guard as _guard
    except ImportError:  # copied outside the plugin
        pass
    else:
        _guard()

import argparse
import bisect
import csv
import hashlib
import json
import math
import os
import random
import re
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the plugin root
from contracts.validate import NOT_OBSERVED_STATUSES, STICKY_STATUSES, UPGRADED  # noqa: E402
from core import constants as K  # noqa: E402
from core.stats._linalg import jacobi_eigh  # noqa: E402
from core.status import (ARTIFACT_LABELS, DEFAULT_LABEL, EXIT_BAD_INPUT, RUN_STATUSES,  # noqa: E402
                         add_status_argument, artifact_labels, exit_code)

TOOL = "momentum_scale_fit"
LABEL = "[General method]"
NULL_FRACTION = 0.75    # a parameter at least this far (squared projection) in the free subspace is not measured
NUMERICAL_FLOOR = 1e-14  # eigenvalues below this fraction of the largest are exact zeros
STEP_FRACTION_MAX = 0.5  # cosmics: a declared grid step above this fraction of the kappa error is refined (G-KAPPA)
REFINE_FRACTION = 0.2    # cosmics: step of the refined points, as a fraction of the current kappa error
REFINE_POINTS = 9        # cosmics: refined points, centred on the minimum (+-0.8 of the error)
REFINE_ITERATIONS = 4    # cosmics: refinements tried before the fit is refused (coarse-kappa-grid)
FLAT_DCHI2 = 0.1         # cosmics: a refined window whose chi2 range is below this is flat (refused; see _refine_kappa)
ERR_AGREEMENT = 2.0      # cosmics: the refined error must lie within this factor of the error that set the window
SCAN_DCHI2 = 1.0         # cosmics: a refined minimum whose chi2 exceeds the declared scan's lowest by this is refused
STEP_NOISE_KAPPA_MAX = 0.3   # cosmics: predicted kappa scatter from template steps, as a fraction of the error
STEP_NOISE_ERROR_MAX = 0.1   # cosmics: predicted relative scatter of the error from template steps
RISE_RATIO_MAX = 4.0     # cosmics: the refined parabola may over-predict the chi2 rise at the declared points by this
LATTICE_TOLERANCE = 0.01   # cosmics: template q/pT within this fraction of h of a lattice of spacing h is one
DUPLICATE_GAP = 1e-9       # cosmics: gaps below this fraction of the q/pT range are one value written twice
LATTICE_MAX_CELLS = 10 ** 8  # cosmics: a finer lattice is not looked for (random entries are not a lattice)
ROUGH_SUBSTEPS = 4         # cosmics: chi2 points per fit-point spacing for the measured step noise (H-KAPPA-TA)
ROUGH_HALF_LAGS = 12       # cosmics: half-width of that scan in fit-point spacings, at most
ROUGH_HALF_ERRORS = 3.0    # cosmics: and at most this many fitted errors (V-H-KAPPA-TA-1)
ROUGH_DEGREE = 6           # cosmics: polynomial removed from the scan's second differences
ROUGH_MIN_DOF = 8          # cosmics: residual second differences kept at least (a lattice coarser than L widens it)
ROUGH_Z = 3.09             # cosmics: one-sided 0.1% quantile: the measured variance's lower bound is used
CONVENTIONS = {
    "model": "q/pT_reco = (q/pT_true) / (1 + s) + delta",
    "correction": "pT_corr = pT / ((1 + s) (1 - q pT delta))",
    "pt": "GeV", "s": "dimensionless", "delta": "1/TeV (c/TeV) in the report; 1/GeV in the propagate block",
    "q": "+1 or -1, the reconstructed charge sign",
    "sources": "arXiv:2007.07624 sec. 6.1 eq. 22 and sec. 6.1.1 eqs. 23-25; arXiv:1206.4071 sec. 6.2.2 eq. 9"}
PROPAGATE = "skills/hep-detector/scripts/propagate_scale_distortion.py"


class InputError(ValueError):
    """Input the tool cannot use (status rejected, exit 2)."""


def _muon_mass():
    return float(K.particle("muon", "mass", unit="GeV").value)


def _z_mass():
    return float(K.particle("Z", "mass", unit="GeV").value)


# ---------------------------------------------------------------- labels (the Stage D input-label rule)
_FIRST = ["failed"] + [x for x in NOT_OBSERVED_STATUSES if x != "failed"]
STICKY_LABELS = tuple(_FIRST + [x for x in STICKY_STATUSES if x not in _FIRST and x != DEFAULT_LABEL]
                      + [DEFAULT_LABEL])
TOKEN_SPLIT = re.compile(r"[,;\s]+")
LABEL_KEYS = ("status", "status_label", "status_labels")
COMMENT_KEY = re.compile(r"^\s*(status_labels|status_label|status)\s*[:=]\s*(.*)$", re.IGNORECASE)


def _tokens(key, text, found):
    """Add the sticky labels of one label value to found; raise InputError (with .carried) on a bad token."""
    for token in (t for t in TOKEN_SPLIT.split(str(text).lower()) if t):
        if token in ARTIFACT_LABELS:
            labels = [token]
        elif key == "status" and token in RUN_STATUSES:
            labels = artifact_labels(token, ())
            if labels is None:
                _label_fail(f"input 'status' {token!r}: a run with this status leaves no artifact to read", found)
        else:
            _label_fail(f"input {key!r}: unknown {'status' if key == 'status' else 'status label'} {token!r}; "
                        f"known labels: {', '.join(ARTIFACT_LABELS)}"
                        + (f"; run statuses: {', '.join(RUN_STATUSES)}" if key == "status" else ""), found)
        found.extend(x for x in labels if x in STICKY_STATUSES)


def _label_fail(msg, found):
    err = InputError(msg)
    err.carried = [x for x in STICKY_LABELS if x in found]
    raise err


def resolve_labels(given, carried):
    """(status_label, status_labels): carried sticky labels plus --status; an upgrade of a sticky input is refused."""
    if given in UPGRADED and carried:
        raise InputError(f"--status {given} would remove the input's sticky label(s) {', '.join(carried)}; a run "
                         "never upgrades an input's label")
    labels = list(carried) + ([given] if given is not None and given not in carried else [])
    labels = labels or [DEFAULT_LABEL]
    return next((x for x in STICKY_LABELS if x in labels), labels[0]), labels


def set_labels(report, given, carried):
    report["status_label"], report["status_labels"] = resolve_labels(given, carried)
    report["not_observed"] = any(x in NOT_OBSERVED_STATUSES for x in report["status_labels"])


# ---------------------------------------------------------------- input


def _finite(text, what):
    try:
        value = float(text)
    except (TypeError, ValueError):
        raise InputError(f"{what}: {text!r} is not a number") from None
    if not math.isfinite(value):
        raise InputError(f"{what}: {text!r} is not finite")
    return value


def _charge(text, what):
    t = str(text).strip()
    if t in ("1", "+1", "1.0", "+1.0", "+"):
        return 1
    if t in ("-1", "-1.0", "-"):
        return -1
    raise InputError(f"{what}: charge {text!r} is not +1 or -1")


def read_csv(path, found):
    """(rows as dicts with lower-case keys, sha256). Label comments and columns are added to found (sticky only)."""
    p = Path(path)
    try:
        raw = p.read_bytes()
    except OSError as e:
        raise InputError(f"cannot read {path}: {e.strerror or e}") from None
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise InputError(f"{path}: not UTF-8 text") from None
    body = []
    for line in text.splitlines():
        if line.lstrip().startswith("#"):
            content = line.lstrip()[1:].strip()
            m = COMMENT_KEY.match(content)
            if m:
                _tokens(m.group(1).lower(), m.group(2), found)
            elif content.split()[:1] and content.split()[0].strip(":,;").upper() in ("SYNTHETIC", "ASIMOV"):
                found.append(content.split()[0].strip(":,;").lower())
            continue
        if line.strip():
            body.append(line)
    if not body:
        raise InputError(f"{path}: no header row")
    reader = csv.DictReader(body)
    if reader.fieldnames is None:
        raise InputError(f"{path}: no header row")
    names = [str(n).strip().lower() for n in reader.fieldnames]
    if len(set(names)) != len(names):
        raise InputError(f"{path}: duplicate column names")
    rows = []
    for k, row in enumerate(reader, start=2):
        if None in row:
            raise InputError(f"{path}: row {k} has more fields than the header")
        r = {str(a).strip().lower(): (b.strip() if isinstance(b, str) else b) for a, b in row.items()}
        if any(v is None for v in r.values()):
            raise InputError(f"{path}: row {k} has fewer fields than the header")
        for key in LABEL_KEYS:
            if key in r and r[key]:
                _tokens(key, r[key], found)
        rows.append(r)
    return rows, hashlib.sha256(raw).hexdigest()


def _weight(r, what):
    if "weight" not in r:
        return 1.0
    w = _finite(r["weight"], f"{what} weight")
    if w < 0:
        raise InputError(f"{what}: weight {w} is negative")
    return w


def _wrap_phi(phi):
    return math.atan2(math.sin(phi), math.cos(phi))


def parse_pairs(rows, path):
    need = ("q1", "pt1", "eta1", "phi1", "q2", "pt2", "eta2", "phi2")
    if not rows:
        raise InputError(f"{path}: no pairs")
    missing = [c for c in need if c not in rows[0]]
    if missing:
        raise InputError(f"{path}: missing column(s) {', '.join(missing)}")
    pairs = []
    for k, r in enumerate(rows, start=1):
        what = f"{path} pair {k}"
        legs = []
        for i in ("1", "2"):
            q = _charge(r["q" + i], what)
            pt = _finite(r["pt" + i], f"{what} pt{i}")
            if pt <= 0:
                raise InputError(f"{what}: pt{i} = {pt} must be > 0")
            eta = _finite(r["eta" + i], f"{what} eta{i}")
            phi = _finite(r["phi" + i], f"{what} phi{i}")
            legs.append((q, pt, eta, _wrap_phi(phi)))
        if legs[0][0] == legs[1][0]:
            raise InputError(f"{what}: same-sign pair (a resonance pair has opposite charges)")
        pairs.append({"legs": legs, "w": _weight(r, what)})
    if sum(p["w"] for p in pairs) <= 0:
        raise InputError(f"{path}: the weights sum to zero")
    return pairs


def parse_muons(rows, path):
    if not rows:
        raise InputError(f"{path}: no muons")
    missing = [c for c in ("q", "pt") if c not in rows[0]]
    if missing:
        raise InputError(f"{path}: missing column(s) {', '.join(missing)}")
    out = []
    for k, r in enumerate(rows, start=1):
        what = f"{path} muon {k}"
        q = _charge(r["q"], what)
        pt = _finite(r["pt"], f"{what} pt")
        if pt <= 0:
            raise InputError(f"{what}: pt = {pt} must be > 0")
        out.append((q * 1000.0 / pt, _weight(r, what), pt))  # q/pT in 1/TeV
    return out


# ---------------------------------------------------------------- kinematics


def _leg4(pt, eta, phi, mmu):
    px, py, pz = pt * math.cos(phi), pt * math.sin(phi), pt * math.sinh(eta)
    return math.sqrt(pt * pt * math.cosh(eta) ** 2 + mmu * mmu), px, py, pz


def mass2_and_slopes(legs_pt, legs, mmu):
    """m^2 of two muons with transverse momenta legs_pt and the slopes d ln m^2 / d ln pT of each leg."""
    (_, _, e1, f1), (_, _, e2, f2) = legs
    E1, x1, y1, z1 = _leg4(legs_pt[0], e1, f1, mmu)
    E2, x2, y2, z2 = _leg4(legs_pt[1], e2, f2, mmu)
    dot = x1 * x2 + y1 * y2 + z1 * z2
    m2 = 2 * mmu * mmu + 2 * (E1 * E2 - dot)
    if not m2 > 0:
        return m2, None
    s1 = 2 * (E2 * legs_pt[0] ** 2 * math.cosh(e1) ** 2 / E1 - dot) / m2
    s2 = 2 * (E1 * legs_pt[1] ** 2 * math.cosh(e2) ** 2 / E2 - dot) / m2
    return m2, (s1, s2)


# ---------------------------------------------------------------- regions


def _json_edge(x):
    return x if math.isfinite(x) else None  # an open edge (the default single eta region) is null in JSON


def make_regions(eta_edges, phi_edges):
    ee = eta_edges or [-math.inf, math.inf]
    pe = phi_edges or [-math.pi, math.pi]
    regions = []
    for i in range(len(ee) - 1):
        for j in range(len(pe) - 1):
            regions.append({"name": f"eta[{ee[i]:g},{ee[i + 1]:g})phi[{pe[j]:g},{pe[j + 1]:g})",
                            "eta": [_json_edge(ee[i]), _json_edge(ee[i + 1])], "phi": [pe[j], pe[j + 1]]})
    return ee, pe, regions


def region_of(eta, phi, ee, pe):
    def idx(x, edges):
        if x < edges[0] or x > edges[-1]:
            return None
        return min(bisect.bisect_right(edges, x) - 1, len(edges) - 2)
    i, j = idx(eta, ee), idx(phi, pe)
    if i is None or j is None:
        return None
    return i * (len(pe) - 1) + j


# ---------------------------------------------------------------- resonance fit


def _scaled_eigen(A, tol):
    n = len(A)
    As = [[A[i][j] * tol[i] * tol[j] for j in range(n)] for i in range(n)]
    info = {}
    vals, vecs = jacobi_eigh(As, info=info)
    if not info.get("converged", True):
        raise ArithmeticError("the eigen-decomposition did not converge")
    cols = [[vecs[k][i] for k in range(n)] for i in range(n)]
    return As, vals, cols


def fit_pairs(pairs, cfg, target_m2, constraint, uniform):
    """One Gauss-Newton fit. uniform: 'free' (no information but the constraint) or 'zero' (held at zero).
    Returns a dict with theta, covariance, spectrum, free modes, iterations and the reasons it did not converge."""
    names, kinds, regs = cfg["names"], cfg["kinds"], cfg["param_region"]
    P = len(names)
    tol = [cfg["tol_s"] if k == "s" else cfg["tol_d"] for k in kinds]
    didx = [i for i, k in enumerate(kinds) if k == "delta"]
    nd = len(didx)
    u = [0.0] * P
    for i in didx:
        u[i] = 1.0 / math.sqrt(nd)
    theta = [0.0] * P
    mmu = cfg["mmu"]
    reasons = []
    out = None
    for iteration in range(1, cfg["max_iterations"] + 2):
        A = [[0.0] * P for _ in range(P)]
        g = [0.0] * P
        sw = swf2 = 0.0
        rows = []
        for pr in pairs:
            legs = pr["legs"]
            pts, dl = [], []
            for leg, (sidx, didx_leg) in zip(legs, pr["pidx"]):
                q, pt = leg[0], leg[1]
                s, d = theta[sidx], theta[didx_leg]
                den = (1.0 + s) * (1.0 - q * pt * d)
                if not den > 0:
                    reasons.append(f"iteration {iteration}: a correction factor (1 + s)(1 - q pT delta) is not "
                                   "positive; the bias is too large for the model")
                    return {"theta": theta, "reasons": reasons, "iterations": iteration}
                pts.append(pt / den)
                dl.append(((sidx, -1.0 / (1.0 + s)), (didx_leg, q * pt / (1.0 - q * pt * d))))
            m2, slopes = mass2_and_slopes(pts, legs, mmu)
            if slopes is None:
                reasons.append("a corrected pair mass is not positive")
                return {"theta": theta, "reasons": reasons, "iterations": iteration}
            f = math.log(m2) - math.log(target_m2)
            row = [0.0] * P
            for slope, dmap in zip(slopes, dl):
                for j, v in dmap:
                    row[j] += slope * v
            proj = sum(row[i] * u[i] for i in range(P))  # the tool takes no common-sagitta information from pairs
            row = [row[i] - proj * u[i] for i in range(P)]
            w = pr["w"]
            sw += w
            swf2 += w * f * f
            rows.append((row, f, w))
        dof = sw - P
        if dof <= 0:
            reasons.append("fewer pairs (sum of weights) than parameters")
            return {"theta": theta, "reasons": reasons, "iterations": iteration}
        sigma2 = swf2 / dof
        if not sigma2 > 0:
            sigma2 = 1e-300
        for row, f, w in rows:
            for i in range(P):
                if row[i] == 0.0:
                    continue
                g[i] -= w * row[i] * f / sigma2
                for j in range(P):
                    A[i][j] += w * row[i] * row[j] / sigma2
        if constraint is not None and uniform == "free":
            c = [1.0 / nd if k == "delta" else 0.0 for k in kinds]
            value, err = constraint
            resid = value - sum(c[i] * theta[i] for i in range(P))
            for i in range(P):
                g[i] += c[i] * resid / err ** 2
                for j in range(P):
                    A[i][j] += c[i] * c[j] / err ** 2
        As, vals, cols = _scaled_eigen(A, tol)
        lmax = max(vals) if vals else 0.0
        if not lmax > 0:
            reasons.append("no information in the pairs")
            return {"theta": theta, "reasons": reasons, "iterations": iteration}
        free, kept = [], []
        for lam, v in zip(vals, cols):
            along_u = sum(v[i] * u[i] for i in range(P)) ** 2
            if uniform == "zero" and along_u > 0.99:
                continue  # held at zero by definition (the reference geometry)
            if lam < cfg["fraction"] * lmax or lam < NUMERICAL_FLOOR * lmax:
                free.append((lam, v))
            else:
                kept.append((lam, v))
        gs = [g[i] * tol[i] for i in range(P)]
        step_u = [0.0] * P
        cov_u = [[0.0] * P for _ in range(P)]
        for lam, v in kept:
            proj = sum(v[i] * gs[i] for i in range(P)) / lam
            for i in range(P):
                step_u[i] += proj * v[i]
                for j in range(P):
                    cov_u[i][j] += v[i] * v[j] / lam
        step = [step_u[i] * tol[i] for i in range(P)]
        cov = [[cov_u[i][j] * tol[i] * tol[j] for j in range(P)] for i in range(P)]
        out = {"theta": theta, "cov": cov, "eigenvalues": vals, "lmax": lmax, "free": free,
               "sigma_f": math.sqrt(sigma2), "sum_w": sw, "iterations": iteration, "reasons": reasons}
        big = 0.0
        for i in range(P):
            err = math.sqrt(cov[i][i]) if cov[i][i] > 0 else 0.0
            if err > 0:
                big = max(big, abs(step[i]) / err)
        if big < cfg["stop_fraction"]:
            out["converged"] = True
            return out
        if iteration > cfg["max_iterations"]:
            break
        theta = [theta[i] + step[i] for i in range(P)]
    reasons.append(f"no convergence within --max-iterations {cfg['max_iterations']}: the largest update is still "
                   f"above {cfg['stop_fraction']} of its uncertainty")
    out = out or {"theta": theta}
    out.update(converged=False, reasons=reasons)
    return out


def _mode_name(v, kinds):
    d2 = sum(v[i] ** 2 for i, k in enumerate(kinds) if k == "delta")
    s2 = 1.0 - d2
    dcomp = [v[i] for i, k in enumerate(kinds) if k == "delta"]
    big = max((abs(x) for x in dcomp), default=0.0)
    if d2 >= 0.9 and big > 0 and (all(x > 0 for x in dcomp) or all(x < 0 for x in dcomp)) and \
            min(abs(x) for x in dcomp) >= 0.5 * big:
        return "global-sagitta"
    if s2 >= 0.9:
        return "scale"
    return "mixed"


def assign(pairs, ee, pe, regions, window, mmu):
    """Region index per leg and the pairs kept (inside the regions and the mass window)."""
    kept, outside, out_window = [], 0, 0
    for pr in pairs:
        ridx = [region_of(leg[2], leg[3], ee, pe) for leg in pr["legs"]]
        if None in ridx:
            outside += 1
            continue
        m2, _ = mass2_and_slopes([leg[1] for leg in pr["legs"]], pr["legs"], mmu)
        if window is not None and not (m2 > 0 and window[0] <= math.sqrt(m2) <= window[1]):
            out_window += 1
            continue
        kept.append(dict(pr, regions=ridx, m2=m2))
    return kept, outside, out_window


def prune_low(kept, nreg, n_min):
    """Drop regions with fewer than n_min legs (and every pair touching them) until stable."""
    dead = set()
    while True:
        counts = [0] * nreg
        for pr in kept:
            for r in pr["regions"]:
                counts[r] += 1
        newly_low = {r for r in range(nreg) if counts[r] < n_min and r not in dead}
        if not newly_low:
            return kept, dead, counts
        dead |= newly_low
        kept = [pr for pr in kept if not (set(pr["regions"]) & dead)]


def build_cfg(regions_live, per_region_scale, args, mmu):
    names, kinds, preg = [], [], []
    sindex, dindex = {}, {}
    if per_region_scale:
        for r in regions_live:
            sindex[r] = len(names)
            names.append(f"s[{r}]")
            kinds.append("s")
            preg.append(r)
    else:
        names.append("s")
        kinds.append("s")
        preg.append(None)
        for r in regions_live:
            sindex[r] = 0
    for r in regions_live:
        dindex[r] = len(names)
        names.append(f"delta[{r}]")
        kinds.append("delta")
        preg.append(r)
    return {"names": names, "kinds": kinds, "param_region": preg, "sindex": sindex, "dindex": dindex,
            "tol_s": args.scale_tolerance, "tol_d": args.sagitta_tolerance / 1000.0, "fraction": args.threshold_fraction,
            "stop_fraction": args.stop_fraction, "max_iterations": args.max_iterations, "mmu": mmu}


def estimator_mass(pairs):
    sw = sum(p["w"] for p in pairs)
    return math.exp(0.5 * sum(p["w"] * math.log(p["m2"]) for p in pairs) / sw)


def prepare(pairs, ee, pe, regions, args, mmu, what):
    kept, outside, out_window = assign(pairs, ee, pe, regions, args.peak_window, mmu)
    kept, dead, counts = prune_low(kept, len(regions), args.n_min)
    return {"kept": kept, "dead": dead, "counts": counts, "outside": outside, "out_window": out_window, "what": what}


def run_resonance(args, found):
    mmu = _muon_mass()
    rows, sha = read_csv(args.pairs, found)
    pairs = parse_pairs(rows, args.pairs)
    ref = None
    if args.reference_sample:
        rrows, rsha = read_csv(args.reference_sample, found)
        ref = (parse_pairs(rrows, args.reference_sample), rsha)
    ee, pe, regions = make_regions(args.eta_edges, args.phi_edges)
    data_sample = prepare(pairs, ee, pe, regions, args, mmu, "data")
    samples = [data_sample]
    if ref is not None:
        samples.append(prepare(ref[0], ee, pe, regions, args, mmu, "reference"))
    dead = set().union(*(s["dead"] for s in samples))
    live = [r for r in range(len(regions)) if r not in dead]
    flags, reasons = [], []
    report = {"method": "resonance: per-pair ln m^2 residual, Gauss-Newton, tolerance-scaled mode analysis",
              "conventions": CONVENTIONS,
              "inputs": {"pairs": str(args.pairs), "pairs_sha256": sha, "pairs_read": len(pairs),
                         "mode": "relative" if ref else "absolute"},
              "declared": {"scale_tolerance": args.scale_tolerance,
                           "sagitta_tolerance_per_tev": args.sagitta_tolerance,
                           "threshold_fraction": args.threshold_fraction, "stop_fraction": args.stop_fraction,
                           "max_iterations": args.max_iterations, "n_min": args.n_min,
                           "null_fraction": NULL_FRACTION, "peak_window_gev": args.peak_window,
                           "eta_edges": args.eta_edges, "phi_edges": args.phi_edges,
                           "scale_per_region": bool(args.scale_per_region)}}
    if ref:
        report["inputs"].update(reference_sample=str(args.reference_sample), reference_sha256=ref[1],
                                reference_pairs_read=len(ref[0]))
    else:
        report["inputs"].update(reference_mass_gev=args.reference_mass, mass_source=args.mass_source,
                                peak_offset_gev=args.peak_offset[0] if args.peak_offset else None,
                                peak_offset_source=args.peak_offset[1] if args.peak_offset else None)
        if not args.peak_offset:
            flags.append("no-lineshape-correction")
    report["regions"] = [dict(reg, index=k, legs={s["what"]: s["counts"][k] for s in samples},
                              fitted=k in live) for k, reg in enumerate(regions)]
    for s in samples:
        report["inputs"][f"{s['what']}_pairs_outside_regions"] = s["outside"]
        report["inputs"][f"{s['what']}_pairs_outside_window"] = s["out_window"]
        report["inputs"][f"{s['what']}_pairs_used"] = len([p for p in s["kept"] if not set(p["regions"]) & dead])
    if dead:
        flags.append("low-counts")
        report["low_count_regions"] = [regions[r]["name"] for r in sorted(dead)]
    constraint = None
    if args.sagitta_constraint:
        constraint = (args.sagitta_constraint[0] / 1000.0, args.sagitta_constraint[1] / 1000.0)
        report["constraint_used"] = {"kind": "common sagitta (mean of delta_r over the fitted regions)",
                                     "value_per_tev": args.sagitta_constraint[0],
                                     "error_per_tev": args.sagitta_constraint[1],
                                     "source": args.sagitta_constraint[2]}
    if not live:
        reasons.append(f"no region has --n-min {args.n_min} legs")
        report.update(status="not-converged", flags=flags, reasons=reasons)
        return report
    cfg = build_cfg(live, args.scale_per_region, args, mmu)
    fits = {}
    for s in samples:
        use = [dict(p, pidx=[(cfg["sindex"][r], cfg["dindex"][r]) for r in p["regions"]])
               for p in s["kept"] if not set(p["regions"]) & dead]
        if len(use) <= len(cfg["names"]):
            reasons.append(f"{s['what']}: {len(use)} pairs for {len(cfg['names'])} parameters")
            continue
        s["use"] = use
        s["estimator_mass_gev"] = estimator_mass(use)
    if reasons:
        report.update(status="not-converged", flags=flags, reasons=reasons)
        return report
    if ref:
        m_t = samples[1]["estimator_mass_gev"]
        fits["reference"] = fit_pairs(samples[1]["use"], cfg, m_t * m_t, None, "zero")
        fits["data"] = fit_pairs(samples[0]["use"], cfg, m_t * m_t, constraint, "free")
        report["target_mass_gev"] = m_t
    else:
        m_t = args.reference_mass + (args.peak_offset[0] if args.peak_offset else 0.0)
        if not m_t > 0:
            raise InputError("--reference-mass plus --peak-offset must be > 0")
        fits["data"] = fit_pairs(samples[0]["use"], cfg, m_t * m_t, constraint, "free")
        report["target_mass_gev"] = m_t
    for s in samples:
        report[f"{s['what']}_estimator_mass_gev"] = s["estimator_mass_gev"]
    report["estimator_mass_gev"] = samples[0]["estimator_mass_gev"]
    converged = all(f.get("converged") for f in fits.values())
    for name, f in fits.items():
        reasons.extend(f"{name}: {r}" for r in f.get("reasons", []))
    if not all("cov" in f for f in fits.values()):
        report.update(status="not-converged", flags=flags, reasons=reasons)
        return report
    P = len(cfg["names"])
    theta = list(fits["data"]["theta"])
    cov = [row[:] for row in fits["data"]["cov"]]
    if ref:
        rt, rc = fits["reference"]["theta"], fits["reference"]["cov"]
        theta = [theta[i] - rt[i] for i in range(P)]
        cov = [[cov[i][j] + rc[i][j] for j in range(P)] for i in range(P)]
    tol = [cfg["tol_s"] if k == "s" else cfg["tol_d"] for k in cfg["kinds"]]
    free_frac = [0.0] * P
    modes = []
    spectra = {}
    for name, f in fits.items():
        spectra[name] = {"eigenvalues_scaled": f["eigenvalues"],
                         "threshold": cfg["fraction"] * f["lmax"], "largest": f["lmax"],
                         "iterations": f["iterations"], "sigma_ln_m2": f["sigma_f"], "sum_weights": f["sum_w"]}
        for lam, v in f["free"]:
            for i in range(P):
                free_frac[i] += v[i] ** 2
            dom = max(range(P), key=lambda i: abs(v[i]))
            modes.append({"sample": name, "name": _mode_name(v, cfg["kinds"]), "eigenvalue_scaled": lam,
                          "fraction_of_largest": lam / f["lmax"], "dominant_parameter": cfg["names"][dom],
                          "vector_scaled": {cfg["names"][i]: v[i] for i in range(P)}})
    if modes:
        flags.insert(0, "unconstrained-mode")
        report["unconstrained_modes"] = modes
    report["spectrum"] = spectra
    params = []
    for i in range(P):
        k, r = cfg["kinds"][i], cfg["param_region"][i]
        factor = 1000.0 if k == "delta" else 1.0
        measured = free_frac[i] < NULL_FRACTION
        err = math.sqrt(cov[i][i]) * factor if cov[i][i] > 0 else 0.0
        item = {"name": cfg["names"][i], "kind": k, "region": regions[r]["name"] if r is not None else "all",
                "unit": "1/TeV" if k == "delta" else "1", "measured": measured,
                "value": theta[i] * factor if measured else None, "uncertainty": err if measured else None,
                "free_fraction": free_frac[i], "tolerance": tol[i] * factor}
        if measured and free_frac[i] > 1e-9:
            item["defined_up_to"] = sorted({m["name"] for m in modes if abs(m["vector_scaled"][cfg["names"][i]])
                                            > 1e-6})
            item["note"] = "the component along the free modes is set to zero (tolerance-scaled coordinates)"
        params.append(item)
    report["parameters"] = params
    if args.covariance:
        report["covariance"] = {"parameters": cfg["names"], "unit": "s: 1; delta: 1/TeV",
                                "matrix": [[cov[i][j] * (1000.0 if cfg["kinds"][i] == "delta" else 1.0)
                                            * (1000.0 if cfg["kinds"][j] == "delta" else 1.0) for j in range(P)]
                                           for i in range(P)]}
    legs_pt = [leg[1] for s in samples[:1] for p in s["use"] for leg in p["legs"]]
    report["anchors"] = {"pt_min_gev": min(legs_pt), "pt_max_gev": max(legs_pt),
                         "note": "the scale and sagitta hold in this pT range; beyond it they are extrapolated"}
    if args.apply_range:
        report["apply_range_gev"] = list(args.apply_range)
        if args.apply_range[0] < min(legs_pt) or args.apply_range[1] > max(legs_pt):
            flags.append("extrapolated")
    # common values for propagate_scale_distortion.py
    dvals = [p for p in params if p["kind"] == "delta"]
    common_delta = None
    if dvals and all(p["measured"] for p in dvals) and not any(m["name"] == "global-sagitta" for m in modes):
        common_delta = sum(p["value"] for p in dvals) / len(dvals)
    svals = [p for p in params if p["kind"] == "s"]
    common_s = svals[0]["value"] if len(svals) == 1 and svals[0]["measured"] else None
    report["propagate"] = propagate_block(common_s, common_delta)
    report.update(status="converged" if converged else "not-converged", flags=flags, reasons=reasons)
    return report


def propagate_block(s, delta_per_tev):
    block = {"tool": PROPAGATE, "note": "the combined map 1/x_m = 1/((1 + s) x) + q delta is the composition of the "
             "two modes; propagate each and add the shifts (first order)"}
    if s is not None:
        block["scale"] = {"mode": "scale", "scale": s, "argv": ["--mode", "scale", "--scale", repr(s)]}
    else:
        block["scale"] = {"omitted": "no single measured scale (per-region scale or a free mode)"}
    if delta_per_tev is not None:
        d = delta_per_tev / 1000.0
        block["inverse_offset"] = {"mode": "inverse-offset", "delta_per_gev": d,
                                   "argv": ["--mode", "inverse-offset", "--delta", repr(d)]}
    else:
        block["inverse_offset"] = {"omitted": "the common sagitta is not measured (free mode, or not measured by "
                                   "this method)"}
    return block


# ---------------------------------------------------------------- cosmics endpoint


def _hist(values, edges):
    h = [0.0] * (len(edges) - 1)
    lost = 0.0
    for x, w in values:
        if x < edges[0] or x >= edges[-1]:
            lost += w
            continue
        h[bisect.bisect_right(edges, x) - 1] += w
    return h, lost


def run_cosmics(args, found):
    rows, sha = read_csv(args.data, found)
    muons = parse_muons(rows, args.data)
    trows, tsha = read_csv(args.template, found)
    tmpl = parse_muons(trows, args.template)
    edges, grid = args.edges, args.kappa_grid
    zero = edges.index(0.0)
    flags, reasons, warnings = [], [], []
    hd, lost_d = _hist([(x, w) for x, w, _ in muons], edges)
    nd_neg, nd_pos = sum(hd[:zero]), sum(hd[zero:])
    counts = {"negative": sum(1 for x, _, _ in muons if edges[0] <= x < 0),
              "positive": sum(1 for x, _, _ in muons if 0 <= x < edges[-1])}
    report = {"method": "cosmics endpoint: template q/pT shifted by kappa, per-sign normalisation, "
                        "chi2 = sum (d - s)^2 / s, parabola through five grid points, delta chi2 = 1",
              "conventions": CONVENTIONS,
              "inputs": {"data": str(args.data), "data_sha256": sha, "template": str(args.template),
                         "template_sha256": tsha, "data_muons": len(muons), "template_muons": len(tmpl),
                         "data_weight_outside_edges": lost_d},
              "declared": {"edges_per_tev": edges, "kappa_grid_per_tev": grid, "n_min": args.n_min,
                           "normalisation": "separately for q/pT < 0 and q/pT > 0 (arXiv:1206.4071 sec. 6.2.2)",
                           "fit_points": 5},
              "data_counts": counts}
    unfitted = {"kappa_per_tev": None, "kappa_uncertainty_per_tev": None, "sagitta_constraint_argv": None,
                "scale": {"measured": False, "value": None, "note": "not measured by the endpoint method"},
                "propagate": propagate_block(None, None)}
    unfitted["propagate"]["scale"] = {"omitted": "not measured by the endpoint method"}
    low = [k for k, v in counts.items() if v < args.n_min]
    if low:
        flags.append("low-counts")
        report["low_count_signs"] = low
        reasons.append(f"charge sign(s) {', '.join(low)} with fewer than --n-min {args.n_min} data muons inside the "
                       "edges: left unfitted; the endpoint needs both signs, so kappa is not fitted")
        report.update(unfitted, status="not-converged", flags=flags, reasons=reasons, warnings=warnings)
        return report
    if nd_neg <= 0 or nd_pos <= 0:
        reasons.append("the data have no entries on one side of q/pT = 0 inside the edges")
        report.update(unfitted, status="not-converged", flags=flags, reasons=reasons, warnings=warnings)
        return report
    sw_t = sum(w for _, w, _ in tmpl)
    sw_d = sum(w for _, w, _ in muons)
    if sw_t < 10 * sw_d:
        warnings.append(f"template weight {sw_t:g} is below ten times the data weight {sw_d:g}: the template's own "
                        "fluctuations are not in chi2 or in its error")
    def chi2_at(kappa):
        """(chi2, data bins without template) of the template shifted by kappa; None when one side is empty."""
        hs, _ = _hist([(x + kappa, w) for x, w, _ in tmpl], edges)
        ns_neg, ns_pos = sum(hs[:zero]), sum(hs[zero:])
        if ns_neg <= 0 or ns_pos <= 0:
            return None
        c, skipped = 0.0, 0
        for b in range(len(hs)):
            norm = nd_neg / ns_neg if b < zero else nd_pos / ns_pos
            sv = hs[b] * norm
            if sv > 0:
                c += (hd[b] - sv) ** 2 / sv
            elif hd[b] > 0:
                skipped += 1
        return c, skipped

    chi2s, empty_bins = [], []
    for kappa in grid:
        got = chi2_at(kappa)
        if got is None:
            reasons.append(f"kappa {kappa:g}: the shifted template is empty on one side of q/pT = 0")
            report.update(unfitted, status="not-converged", flags=flags, reasons=reasons, warnings=warnings)
            return report
        chi2s.append(got[0])
        empty_bins.append(got[1])
    report["scan"] = [{"kappa_per_tev": k, "chi2": c, "data_bins_without_template": e}
                      for k, c, e in zip(grid, chi2s, empty_bins)]
    imin = min(range(len(grid)), key=lambda i: chi2s[i])
    lo = min(max(imin - 2, 0), len(grid) - 5)
    pts = list(range(lo, lo + 5))
    a, b, c = _parabola([grid[i] for i in pts], [chi2s[i] for i in pts])
    report["parabola"] = {"points": [grid[i] for i in pts], "a": a, "b": b, "c": c}
    edge = imin in (0, len(grid) - 1)
    kappa = err = None
    if a > 0:
        kappa = -b / (2 * a)
        err = 1.0 / math.sqrt(a)
        if not grid[0] <= kappa <= grid[-1]:
            edge = True
    else:
        reasons.append("the parabola has no minimum (a <= 0)")
    if edge:
        flags.append("minimum-at-grid-edge")
        reasons.append("the chi2 minimum is on or beyond the edge of the kappa grid: extend the grid")
    converged = a > 0 and not edge
    step = max(grid[i + 1] - grid[i] for i in pts[:-1])
    refinement = {"declared_step_per_tev": step, "step_fraction_max": STEP_FRACTION_MAX, "refined": False}
    if converged and step > STEP_FRACTION_MAX * err:
        refined = _refine_kappa(chi2_at, kappa, err, grid[0], grid[-1], list(zip(grid, chi2s)))
        refinement.update(refined=True, refine_fraction=REFINE_FRACTION, refine_points=REFINE_POINTS,
                          declared_fit={"kappa_per_tev": kappa, "kappa_uncertainty_per_tev": err,
                                        "parabola": report["parabola"]},
                          iterations=refined["iterations"])
        if refined.get("scan_check"):
            refinement["scan_check"] = refined["scan_check"]
        if refined["failure"]:
            converged = False
            flags.append("coarse-kappa-grid")
            reasons.append(f"the declared kappa grid step {step:g}/TeV at the minimum exceeds {STEP_FRACTION_MAX:g} of "
                           f"the fitted error {err:g}/TeV and the refinement around the minimum failed: "
                           f"{refined['failure']}; " + _refine_remedy(refined["cause"]))
        else:
            kappa, err = refined["kappa"], refined["err"]
            report["parabola"] = refined["parabola"]
            report["method"] += (f"; the declared step exceeded {STEP_FRACTION_MAX:g} of the error, so the parabola "
                                 f"is refitted to {REFINE_POINTS} points around the minimum, step "
                                 f"{REFINE_FRACTION:g} of the error (refinement block)")
            warnings.append(f"the declared kappa grid step {step:g}/TeV at the minimum exceeds {STEP_FRACTION_MAX:g} "
                            f"of the fitted error: kappa {refinement['declared_fit']['kappa_per_tev']:g} -> {kappa:g} "
                            f"/TeV after refining the grid around the minimum (refinement block)")
    report["refinement"] = refinement
    common_weight = tmpl[0][1] if tmpl else None
    noise = None
    if converged and common_weight and all(w == common_weight for _, w, _ in tmpl):
        # equal weights (any value, e.g. a normalisation) are single entries: count them (H-KAPPA2, V-H-KAPPA2-1)
        entries_k, _ = _hist([(x + kappa, 1.0) for x, _, _ in tmpl], edges)
        par = report["parabola"]
        noise = _step_noise(hd, entries_k, zero, edges, par["points"], par["a"], par["b"])
        noise.update(common_weight=common_weight, kappa_sd_fraction_max=STEP_NOISE_KAPPA_MAX,
                     error_sd_fraction_max=STEP_NOISE_ERROR_MAX)
        what = "the template's single entries (equal weights)"
        more = "more entries (the scatter falls as the square root of the template size)"
    lattice = _lattice_spacing([x for x, _, _ in tmpl]) if converged and noise is None else None
    if lattice is not None:
        # every lattice is checked (H-KAPPA-SL, author's decision 2026-12-01): cells filled from a random sample have
        # the steps of the entries they hold, each cell's variance from the second differences of the cell weights;
        # expected-value cells give only their curvature, a tiny predicted scatter
        cells = _lattice_cells(tmpl, lattice)
        sums_k, _ = _hist([(x + kappa, w) for x, w, _ in tmpl], edges)
        squares_k, _ = _hist([(x + kappa, v) for x, v in cells["variances"]], edges)
        par = report["parabola"]
        noise = _step_noise(hd, sums_k, zero, edges, par["points"], par["a"], par["b"], step_var=squares_k)
        sv = sum(v for _, v in cells["variances"])
        noise.update(weights="lattice", lattice=cells["summary"],
                     effective_entries=sw_t * sw_t / sv if sv > 0 else None,
                     kappa_sd_fraction_max=STEP_NOISE_KAPPA_MAX, error_sd_fraction_max=STEP_NOISE_ERROR_MAX)
        what = (f"the template's lattice cells ({lattice:.4g}/TeV; cell variances from the second differences of "
                "neighbouring cell weights, "
                + (f"{noise['effective_entries']:.4g} effective entries)" if sv > 0 else "no scatter)"))
        more = ("more entries per cell, if the cells were filled from a sample (the scatter falls as the square root "
                "of the effective entries); for a template of expected values, finer cells without gaps (the curvature "
                "of coarse cells, cuts, gaps and steps between blocks of cells count as scatter)")
    elif converged and noise is None and lattice is None:
        # unequal weights at random positions (a weighted simulated sample): the same steps, each of its entry's
        # weight, so their variance comes from the sum of squared weights (H-KAPPA-WR, V-H-KAPPA2-2)
        sums_k, _ = _hist([(x + kappa, w) for x, w, _ in tmpl], edges)
        squares_k, _ = _hist([(x + kappa, w * w) for x, w, _ in tmpl], edges)
        par = report["parabola"]
        noise = _step_noise(hd, sums_k, zero, edges, par["points"], par["a"], par["b"], step_var=squares_k)
        sw2_t = sum(w * w for _, w, _ in tmpl)
        noise.update(weights="unequal", effective_entries=sw_t * sw_t / sw2_t if sw2_t > 0 else 0.0,
                     kappa_sd_fraction_max=STEP_NOISE_KAPPA_MAX, error_sd_fraction_max=STEP_NOISE_ERROR_MAX)
        what = ("the template's randomly placed weighted entries (unequal weights, not on a lattice; step variance "
                f"from the sum of squared weights, {noise['effective_entries']:.4g} effective entries)")
        more = ("more entries (the scatter falls as the square root of the effective entries, (sum w)^2 / sum w^2; "
                "an exact template is recognised only on one regular q/pT lattice written with pT at full precision)")
    if noise is not None:
        report["template_step_noise"] = noise
        if noise["kappa_sd_per_tev"] > STEP_NOISE_KAPPA_MAX * err or noise["error_sd_fraction"] > STEP_NOISE_ERROR_MAX:
            converged = False
            flags.append("template-step-noise")
            reasons.append(
                f"{what} make chi2 a step function of kappa: over the fit "
                f"points ({par['points'][0]:g} to {par['points'][-1]:g}/TeV) these steps are predicted to scatter "
                f"kappa by about {noise['kappa_sd_per_tev']:.3g}/TeV ({noise['kappa_sd_per_tev'] / err:.2g} of the "
                f"fitted error {err:.3g}/TeV; at most {STEP_NOISE_KAPPA_MAX:g}) and the error by "
                f"{noise['error_sd_fraction']:.2g} of itself (at most {STEP_NOISE_ERROR_MAX:g}), so kappa and its "
                f"error are not reliable to that tolerance; use a template with {more} or an exact (expected-value) "
                "template")
    if converged:
        # whatever made the template (H-KAPPA-TA): the step noise measured on chi2 itself
        par = report["parabola"]
        cell = _lattice_spacing([x for x, _, _ in tmpl]) if "common_weight" in noise else lattice
        rough = _chi2_roughness(tmpl, hd, edges, zero, kappa, par["points"], par["a"], par["b"], noise["d_per_tev"],
                                cell)
        report["chi2_roughness"] = rough
        if rough is None:
            converged = False
            flags.append("template-step-noise")
            reasons.append("chi2 could not be scanned for its step noise around the minimum (the shifted template is "
                           "empty on one side of q/pT = 0 within the scan, at most kappa +- "
                           f"{ROUGH_HALF_ERRORS:g} errors): use a template covering a wider q/pT range")
        elif rough["model_excluded"] and (rough["d_upper_per_tev"] is None
                                          or rough["kappa_sd_per_tev"] > STEP_NOISE_KAPPA_MAX * err
                                          or rough["error_sd_fraction"] > STEP_NOISE_ERROR_MAX):
            converged = False
            flags.append("template-step-noise")
            upper = ("no upper bound (too few degrees of freedom)" if rough["d_upper_per_tev"] is None else
                     f"its upper bound {rough['d_upper_per_tev']:.3g} scatters kappa by about "
                     f"{rough['kappa_sd_per_tev']:.3g}/TeV ({rough['kappa_sd_per_tev'] / err:.2g} of the fitted error "
                     f"{err:.3g}/TeV; at most {STEP_NOISE_KAPPA_MAX:g}) and the error by "
                     f"{rough['error_sd_fraction']:.2g} of itself (at most {STEP_NOISE_ERROR_MAX:g})")
            reasons.append(
                f"chi2 itself is not smooth on the scale of the fit points: its second differences at lag "
                f"{rough['lag_per_tev']:.3g}/TeV over {rough['window_per_tev'][0]:.4g} to "
                f"{rough['window_per_tev'][1]:.4g}/TeV scatter like a random walk of {rough['d_measured_per_tev']:.3g} "
                f"per 1/TeV at the minimum (one-sided bounds at z = {ROUGH_Z:g}, {rough['dof']:.3g} degrees of "
                f"freedom: at least {rough['d_lower_per_tev']:.3g}), more than the {noise['d_per_tev']:.3g} the "
                f"template's step model predicts, so that model does not hold for this template; {upper}: the "
                "template fluctuates on the fit's scale more than its entries or cells show (for example a sample "
                "smoothed, interpolated or rebinned onto finer cells before it was written); use a template with "
                "more entries, written as filled (rows or cells, not smoothed), or an exact (expected-value) template")
    report["kappa_per_tev"] = kappa if converged else None
    report["kappa_uncertainty_per_tev"] = err if converged else None
    report["scale"] = {"measured": False, "value": None,
                       "note": "the endpoint is blind to a multiplicative scale (it leaves the minimum at zero); "
                               "take the scale from a resonance fit and extrapolate it with an uncertainty"}
    pts_pt = [pt for x, _, pt in muons if edges[0] <= x < edges[-1]]
    report["anchors"] = {"pt_min_gev": min(pts_pt), "pt_max_gev": max(pts_pt),
                         "note": "kappa holds for the pT range of the cosmic muons used"}
    if args.apply_range:
        report["apply_range_gev"] = list(args.apply_range)
        if args.apply_range[0] < min(pts_pt) or args.apply_range[1] > max(pts_pt):
            flags.append("extrapolated")
    report["sagitta_constraint_argv"] = (["--sagitta-constraint", repr(kappa), repr(err),
                                          f"cosmics endpoint fit of {Path(args.data).name}"] if converged else None)
    report["propagate"] = propagate_block(None, kappa if converged else None)
    report["propagate"]["scale"] = {"omitted": "not measured by the endpoint method"}
    report.update(status="converged" if converged else "not-converged", flags=flags, reasons=reasons,
                  warnings=warnings)
    return report


def _step_noise(hd, hs, zero, edges, xs, a, b, step_var=None):
    """Predicted effect of a template's single entries (hs: entries per bin, equal weights) on the parabola through
    xs (H-KAPPA2, G-KAPPA-TEMPLATE-WEIGHT). Shifting the template by kappa moves single entries across the bin
    edges, so chi2 is a step function of kappa; the steps at the edges are independent, so chi2 minus its smooth
    part is a random walk with variance D per unit kappa, D = sum over the inner edges of rho_e (n_{b+1} g_{b+1} -
    n_b g_b)^2: rho_e the template entries per 1/TeV at the edge (the two adjacent bins' entries over their widths),
    n the per-sign normalisation, g_b = d chi2 / d s_b = 1 - d_b^2 / s_b^2 (Pearson chi2). With cov(y_i, y_j) = D
    min(u_i, u_j) (u from the first point) the least-squares parabola's minimum and curvature a get variances c^T M
    c for their linear coefficients c; returned: D, kappa_sd_per_tev and error_sd_fraction (half the relative sd of
    a, since the error is a^-1/2). The model matches the variance of chi2 increments over 0.001/TeV steps within
    about 20% for templates of 10, 50 and 250 times 2000 data muons (H-KAPPA2 study).
    Weighted entries at random positions (H-KAPPA-WR): hs holds the weight sums per bin and step_var the sums of
    squared weights. An entry of weight w crossing edge e moves chi2 by w (n_{b+1} g_{b+1} - n_b g_b); the crossings
    are a Poisson process in kappa whose jumps carry independent weights (a compound Poisson process), so the
    variance per 1/TeV is the density of sum w^2 at the edge times the squared jump: rho_e above becomes (step_var of
    the two adjacent bins) over their widths. With equal weights c this is the entry-count formula (c^2 entries times
    (n / c)^2), and step_var=None (the entry counts) keeps its arithmetic unchanged."""
    d = _walk_variance(hd, hs, zero, edges, hs if step_var is None else step_var)
    kappa_sd, error_sd = _walk_scatter(d, xs, a, b)
    return {"d_per_tev": d, "kappa_sd_per_tev": kappa_sd, "error_sd_fraction": error_sd}


def _walk_variance(hd, hs, zero, edges, step_var):
    """D of _step_noise: the model's random-walk variance of chi2 per 1/TeV from the template's bin contents hs and
    the step variances step_var per bin (entry counts, sums of squared weights or lattice cell variances)."""
    nb = len(hs)
    ns = (sum(hs[:zero]), sum(hs[zero:]))
    nd = (sum(hd[:zero]), sum(hd[zero:]))
    n = [nd[0] / ns[0] if b < zero else nd[1] / ns[1] for b in range(nb)]
    g = [1.0 - hd[b] ** 2 / (hs[b] * n[b]) ** 2 if hs[b] > 0 else 0.0 for b in range(nb)]
    d = 0.0
    for e in range(1, nb):
        rho = (step_var[e - 1] + step_var[e]) / (edges[e + 1] - edges[e - 1])
        d += rho * (n[e] * g[e] - n[e - 1] * g[e - 1]) ** 2
    return d


def _walk_scatter(d, xs, a, b):
    """Standard deviations of the minimum (1/TeV) and of the error (as a fraction) of the least-squares parabola
    y = a x^2 + b x + c through xs when chi2 carries a random walk of variance d per 1/TeV (_step_noise)."""
    x0 = sum(xs) / len(xs)
    rows = [[(x - x0) ** 2, x - x0, 1.0] for x in xs]
    m = [[sum(r[i] * r[j] for r in rows) for j in range(3)] for i in range(3)]
    inv = [_solve3(m, [1.0 if k == i else 0.0 for k in range(3)]) for i in range(3)]   # columns of m^-1
    coef = [[sum(inv[k][i] * r[k] for k in range(3)) for r in rows] for i in range(3)]  # a, b', c' per point
    bc = b + 2 * a * x0   # the slope at x0 (centred coordinates)
    ck = [-cb_i / (2 * a) + bc * ca_i / (2 * a * a) for ca_i, cb_i in zip(coef[0], coef[1])]   # kappa = x0 - bc / 2a
    u = [x - xs[0] for x in xs]

    def var(c):
        return d * sum(c[i] * c[j] * min(u[i], u[j]) for i in range(len(xs)) for j in range(len(xs)))
    return math.sqrt(max(var(ck), 0.0)), 0.5 * math.sqrt(max(var(coef[0]), 0.0)) / a


def _chi2_roughness(tmpl, hd, edges, zero, kappa, xs, a, b, d_model, cell=None):
    """Step noise measured on chi2 itself, whatever made the template (H-KAPPA-TA). chi2 is evaluated over kappa +- H,
    H = min(ROUGH_HALF_LAGS L, ROUGH_HALF_ERRORS err) (L the fit points' smallest spacing, err = a^-1/2), at points s
    = L / ROUGH_SUBSTEPS apart (on a lattice of spacing cell: a whole number of cells, so that the cells'
    deterministic steps cancel); its second differences at lag m s (about L) have a polynomial of degree ROUGH_DEGREE
    in kappa removed (the smooth chi2's own curvature). For a random walk of variance D per 1/TeV the residuals' sum
    of squares has mean D E and variance 2 D^2 V (E and V exact for the operator, the removal included), so sum / E
    measures D over the window; it is a chi2-like variable of dof = E^2 / V degrees of freedom (Satterthwaite). The
    step variance is not the same over the window (the jumps grow with the data-template mismatch away from the
    minimum, V-H-KAPPA-TA-1), so it is referred to the minimum with the shape of a walk whose step variance follows
    the template's own weight (_walk_variance with the template's bin contents as both): evaluated at every lag point
    of the window and at kappa, d_measured = sum / E x D(kappa) / mean D(window) (factor 1 if that mean is 0). One-sided
    bounds d_lower and d_upper at ROUGH_Z (quantiles of chi2_dof / dof, Wilson-Hilferty). model_excluded: d_lower >
    d_model (the template's step model, at the 0.1% level, does not describe this chi2); the scatter of the fit from
    d_upper (_walk_scatter, as for the predicted D) is what run_cosmics then holds against the limits. At least
    ROUGH_MIN_DOF residuals are kept (a lattice coarser than L, or few lags within the errors, widens the window).
    None when a shifted template is empty on one side."""
    def sorted_cum(rows):
        rows = sorted(rows)
        cum = [0.0]
        for _, v in rows:
            cum.append(cum[-1] + v)
        return [x for x, _ in rows], cum

    def binned(xc, k):
        x, cum = xc
        at = [cum[bisect.bisect_left(x, e - k)] for e in edges]
        return [hi - lo for lo, hi in zip(at, at[1:])]
    tw = sorted_cum([(x, w) for x, w, _ in tmpl])
    nd_neg, nd_pos = sum(hd[:zero]), sum(hd[zero:])

    def chi2(k):
        hs = binned(tw, k)
        ns_neg, ns_pos = sum(hs[:zero]), sum(hs[zero:])
        if ns_neg <= 0 or ns_pos <= 0:
            return None
        c = 0.0
        for j, h in enumerate(hs):
            sv = h * (nd_neg / ns_neg if j < zero else nd_pos / ns_pos)
            if sv > 0:
                c += (hd[j] - sv) ** 2 / sv
        return c
    lag = min(q - p for p, q in zip(xs, xs[1:]))
    if cell:   # a lattice: points a whole number of cells apart, so the cells' deterministic steps cancel
        s = cell * max(1, round(lag / (ROUGH_SUBSTEPS * cell)))
        m = max(1, round(lag / s))
    else:
        m, s = ROUGH_SUBSTEPS, lag / ROUGH_SUBSTEPS
    reach = min(ROUGH_HALF_LAGS * lag, ROUGH_HALF_ERRORS / math.sqrt(a))
    half = max(int(round(reach / s)), m + (ROUGH_DEGREE + ROUGH_MIN_DOF + 1) // 2 + 1)
    ys = [chi2(kappa + s * j) for j in range(-half, half + 1)]
    if any(y is None for y in ys):
        return None
    d, dof, upper, lower = _roughness(ys, m, s)
    at = [kappa + s * j for j in range(-half + m, half - m + 1, m)]
    walk_d = []
    for k in [kappa] + at:
        hs = binned(tw, k)
        walk_d.append(_walk_variance(hd, hs, zero, edges, hs))
    mean_d = sum(walk_d[1:]) / len(at)
    shape = walk_d[0] / mean_d if mean_d > 0 else 1.0
    d *= shape
    d_lower = d / upper
    d_upper = d / lower if lower > 0 else None   # None: too few degrees of freedom for an upper bound
    kappa_sd, error_sd = _walk_scatter(d_upper, xs, a, b) if lower > 0 else (None, None)
    return {"lag_per_tev": m * s, "step_per_tev": s, "points": len(ys),
            "window_per_tev": [kappa - s * half, kappa + s * half],
            "polynomial_degree": ROUGH_DEGREE, "window_over_minimum": 1.0 / shape if shape > 0 else None,
            "d_measured_per_tev": d, "dof": dof, "z": ROUGH_Z,
            "d_lower_per_tev": d_lower, "d_upper_per_tev": d_upper, "d_model_per_tev": d_model,
            "model_excluded": d_lower > d_model, "kappa_sd_per_tev": kappa_sd, "error_sd_fraction": error_sd,
            "kappa_sd_fraction_max": STEP_NOISE_KAPPA_MAX, "error_sd_fraction_max": STEP_NOISE_ERROR_MAX}


def _roughness(ys, m, s):
    """(d_measured, dof, upper and lower quantile factors) of chi2 values ys at points s apart, second differences
    at lag m points (_chi2_roughness)."""
    dd = [ys[j + m] - 2.0 * ys[j] + ys[j - m] for j in range(m, len(ys) - m)]
    n = len(dd)
    basis = []   # orthonormal polynomials in kappa (Gram-Schmidt on the points)
    for k in range(ROUGH_DEGREE + 1):
        v = [(2.0 * j / (n - 1) - 1.0) ** k for j in range(n)]
        for q in basis:
            f = sum(x * y for x, y in zip(v, q))
            v = [x - f * y for x, y in zip(v, q)]
        norm = math.sqrt(sum(x * x for x in v))
        basis.append([x / norm for x in v])
    r = dd
    for q in basis:
        f = sum(x * y for x, y in zip(r, q))
        r = [x - f * y for x, y in zip(r, q)]

    def tri(t):   # covariance of the lag-m increments of a unit random walk, t points apart
        return s * max(0, m - abs(t))
    band = 2 * m
    cov = [2.0 * tri(t) - tri(t + m) - tri(t - m) for t in range(band + 1)]   # of the second differences
    cq = [[sum(cov[abs(i - j)] * q[j] for j in range(max(0, i - band), min(n, i + band + 1))) for q in basis]
          for i in range(n)]
    qa = [[sum(basis[k][i] * cq[i][l] for i in range(n)) for l in range(len(basis))] for k in range(len(basis))]
    qqa = [[sum(basis[k][i] * qa[k][l] for k in range(len(basis))) for l in range(len(basis))] for i in range(n)]
    expect = var = 0.0
    for i in range(n):
        for j in range(n):
            c = cov[abs(i - j)] if abs(i - j) <= band else 0.0
            for k in range(len(basis)):
                c -= basis[k][i] * cq[j][k] + cq[i][k] * basis[k][j] - qqa[i][k] * basis[k][j]
            var += c * c
            if i == j:
                expect += c
    d = sum(x * x for x in r) / expect
    dof = expect * expect / var
    t = 2.0 / (9.0 * dof)
    upper = max(1.0 - t + ROUGH_Z * math.sqrt(t), 0.0) ** 3   # quantiles of chi2_dof / dof (Wilson-Hilferty)
    lower = max(1.0 - t - ROUGH_Z * math.sqrt(t), 0.0) ** 3
    return d, dof, upper, lower


def _lattice_spacing(xs):
    """The spacing h when every template q/pT lies on one regular lattice (within LATTICE_TOLERANCE of h), else None.
    An exact (expected-value) template written as weighted cells is such a lattice, and so is a sample filled into
    cells; a lattice is checked with cell variances from second differences (_lattice_cells). h is the smallest gap
    between distinct values
    (gaps below DUPLICATE_GAP of the range are equal values written with rounding), then refitted to the whole range;
    entries at random positions miss such a lattice."""
    v = sorted(set(xs))
    if len(v) < 3:
        return None
    span = v[-1] - v[0]
    floor = DUPLICATE_GAP * max(abs(v[0]), abs(v[-1]), span)
    gaps = [q - p for p, q in zip(v, v[1:]) if q - p > floor]
    if not gaps or span <= 0:
        return None
    steps = round(span / min(gaps))
    if steps < 2 or steps > LATTICE_MAX_CELLS:
        return None
    h = span / steps
    for x in v:
        r = (x - v[0]) / h
        if abs(r - round(r)) > LATTICE_TOLERANCE:
            return None
    return h


def _lattice_cells(tmpl, h):
    """Cell variances of a template whose q/pT lie on a lattice of spacing h (H-KAPPA-SL, V-H-KAPPA-WR-1). Rows on
    one lattice site are summed into a cell (a row of weight 0 is a cell of weight 0, the same as an empty site).
    Each lattice site (the cells and their empty neighbours, weight 0) gets the variance d_i^2 / 6 of its second
    difference d_i = w_(i-1) - 2 w_i + w_(i+1): for cells filled from a random sample
    E[d_i^2] = v_(i-1) + 4 v_i + v_(i+1) + c_i^2
    (c_i the density's curvature), so the sum is the cells' compound-Poisson variance (the sum of the entries' squared
    weights) whatever the weights, plus a non-negative curvature term; for expected-value cells only the curvature
    term is left, so the predicted step noise of a smooth exact template is tiny. The identity needs independent cell
    scatter: cells smoothed, interpolated or rebinned onto a finer lattice before they are written share their scatter
    and are not detected here (V-H-KAPPA-SL-10; their effective_entries far exceed the sample's): _chi2_roughness
    measures them on chi2 (H-KAPPA-TA). Every lattice is checked
    with it (author's decision 2026-12-01: an earlier classification by the sign changes of d, used to skip the
    check, was defeated by sparse cells on floors, pedestals and smooth underlays, V-H-KAPPA-SL-1, -6, -7). Returns
    {"summary": {spacing_per_tev, cells, sites}, "variances": [(q/pT, variance)]}."""
    cells, where = {}, {}
    ref = None
    for x, w, _ in tmpl:
        if ref is None:
            ref = x
        i = int(round((x - ref) / h))
        cells[i] = cells.get(i, 0.0) + w
        where.setdefault(i, x)
    variances = []
    sites = sorted({j for i in cells for j in (i - 1, i, i + 1)})
    for i in sites:
        d = cells.get(i - 1, 0.0) - 2.0 * cells.get(i, 0.0) + cells.get(i + 1, 0.0)
        if d != 0.0:
            variances.append((where[i] if i in where else ref + i * h, d * d / 6.0))
    return {"summary": {"spacing_per_tev": h, "cells": len(cells), "sites": len(sites)}, "variances": variances}


def _refine_remedy(cause):
    if cause == "template":
        return ("first use a template with more (or weighted, smoother) entries, so that chi2 is smooth on the scale "
                f"of the error; then a grid with a step of at most {STEP_FRACTION_MAX:g} of the error near the minimum")
    if cause == "declared-error":
        return (f"give a grid with a step of at most {STEP_FRACTION_MAX:g} of the error near the minimum (the declared "
                "grid's own error set this window and may be no measurement); if that grid is refused too, use a "
                "template with more (or weighted, smoother) entries")
    if cause == "rounds":
        return (f"give a grid with a step of at most {STEP_FRACTION_MAX:g} of the error near the minimum (such a grid "
                "is used as given, without refinement); if that grid is refused too, use a template with more (or "
                "weighted, smoother) entries")
    return (f"give a grid with a step of at most {STEP_FRACTION_MAX:g} of the error near the minimum, covering the "
            "minimum")


def _refine_kappa(chi2_at, kappa, err, lo, hi, declared):
    """Refit the parabola to REFINE_POINTS points centred on the current minimum with a step of REFINE_FRACTION of
    the current error (at most REFINE_ITERATIONS rounds). A round is accepted only when it is consistent on both
    sides: the new minimum lies within one step of the centre, the step is at most STEP_FRACTION_MAX of the new
    error, and the new error agrees with the error that set the window within ERR_AGREEMENT (a factor 2 either way);
    otherwise the next round is centred on the new minimum with the new error. Refused (failure) when a shifted
    template is empty on one side, the refined minimum leaves the declared grid [lo, hi], the parabola has no
    minimum, the window is flat (chi2 range below FLAT_DCHI2), no round is accepted, or the accepted round disagrees
    with the declared scan (declared: its (kappa, chi2) points; H-KAPPA2, G-KAPPA-FALSE-MINIMUM): (a) its lowest chi2
    exceeds the declared scan's lowest by more than SCAN_DCHI2: the window holds a local minimum, not the chi2 minimum
    (at the chi2 minimum the accepted round's best point, within 0.1 of the error of it, lies at most about 0.01
    above it, and no declared point lies below it); or (b) at both declared points next to the refined minimum the
    refined parabola predicts a chi2 rise a (k - kappa)^2 above RISE_RATIO_MAX (4) times the rise the scan shows
    (counted from the round's lowest chi2, at least 1): the refined error is then more than a factor 2 too small, a
    curvature made by chi2 steps from a template's finite entries on the window's scale (with the right error the
    endpoint chi2, which grows more slowly than a parabola far from its minimum, gives ratios of about 2 or less at
    0.5 to 1/TeV steps, H-KAPPA2 study).
    Why: a least-squares parabola through a chi2 that is not quadratic moves the minimum in proportion to
    c3 W^2 / a (cubic term c3, curvature a, half-width W of the points), so the window, not the number of points,
    bounds the bias: +-0.8 sigma here against +-3.6 sigma for five points at a step of 1.8 sigma (about 1/20 of that
    bias); the nine points average the steps a template's finite entries leave in chi2. With the window's error
    right, chi2 rises by 0.8^2 = 0.64 at its ends; a range below FLAT_DCHI2 = 0.1 means the window spans less than
    +-0.32 of the actual error, or chi2 does not change there at all (entries too sparse), so its curvature (a
    rounding-noise a > 0 gives an error of hundreds per TeV) is no measurement. An error outside a factor 2 of the
    window's means the window spanned under +-0.4 or over +-1.6 of it: too little rise, or four times the cubic-term
    shift. Returns kappa, err, parabola, the iterations, failure (None, or why) and cause for the remedy: "template"
    when chi2 is not smooth on the scale of a refined error (finite template entries), "declared-error" when that
    happens in the first round, whose window the declared grid's error set (on a very coarse grid that error can be
    far too small), "rounds" when no round was accepted within REFINE_ITERATIONS (H-KAPPA2: on smooth templates most
    of these converge with more rounds or on a grid at most 0.5 of the error, so the remedy leads with the grid), "grid"
    otherwise."""
    iterations = []
    for _ in range(REFINE_ITERATIONS):
        h = REFINE_FRACTION * err
        half = REFINE_POINTS // 2
        xs = [kappa + h * j for j in range(-half, half + 1)]
        scan = []
        for x in xs:
            got = chi2_at(x)
            if got is None:
                return {"failure": f"kappa {x:g}: the shifted template is empty on one side of q/pT = 0",
                        "cause": "grid", "iterations": iterations}
            scan.append({"kappa_per_tev": x, "chi2": got[0], "data_bins_without_template": got[1]})
        ys = [p["chi2"] for p in scan]
        a, b, c = _parabola(xs, ys)
        step = {"step_per_tev": h, "scan": scan, "parabola": {"points": xs, "a": a, "b": b, "c": c}}
        iterations.append(step)
        if max(ys) - min(ys) < FLAT_DCHI2:
            return {"failure": f"chi2 is flat over the refined points (step {h:g}/TeV): its range "
                               f"{max(ys) - min(ys):g} is below {FLAT_DCHI2:g} (0.64 expected), so the window holds "
                               "no curvature (template entries too sparse on the scale of the error, or a window "
                               "error that is no measurement?)",
                    "cause": "template" if len(iterations) > 1 else "declared-error", "iterations": iterations}
        if not a > 0:
            return {"failure": f"the parabola through the refined points (step {h:g}/TeV) has no minimum (a <= 0): "
                               "the chi2 is not smooth on the scale of the error (a template too coarse or too "
                               "small?)", "cause": "template" if len(iterations) > 1 else "declared-error",
                    "iterations": iterations}
        new_kappa, new_err = -b / (2 * a), 1.0 / math.sqrt(a)
        step.update(kappa_per_tev=new_kappa, kappa_uncertainty_per_tev=new_err)
        if not lo <= new_kappa <= hi:
            return {"failure": f"the refined minimum {new_kappa:g}/TeV left the declared grid [{lo:g}, {hi:g}]",
                    "cause": "grid", "iterations": iterations}
        if (h <= STEP_FRACTION_MAX * new_err and abs(new_kappa - kappa) <= h
                and err / ERR_AGREEMENT <= new_err <= ERR_AGREEMENT * err):
            best = min(declared, key=lambda kc: kc[1])
            if min(ys) > best[1] + SCAN_DCHI2:
                return {"failure": f"the refined minimum {new_kappa:g}/TeV (lowest chi2 {min(ys):g} over its points) "
                                   f"is worse than the declared grid point {best[0]:g}/TeV (chi2 {best[1]:g}) by more "
                                   f"than {SCAN_DCHI2:g}: a local minimum, not the chi2 minimum (the declared grid's "
                                   "parabola is no measurement so far from the quadratic region)",
                        "cause": "declared-error", "iterations": iterations}
            below = [kc for kc in declared if kc[0] < new_kappa]
            above = [kc for kc in declared if kc[0] > new_kappa]
            bracket = [x for x in (below[-1] if below else None, above[0] if above else None) if x is not None]
            check = {"lowest_declared": {"kappa_per_tev": best[0], "chi2": best[1]}, "rise_ratio_max": RISE_RATIO_MAX,
                     "bracket": [{"kappa_per_tev": k, "chi2_rise": cv - min(ys),
                                  "parabola_rise": a * (k - new_kappa) ** 2,
                                  "ratio": a * (k - new_kappa) ** 2 / max(cv - min(ys), 1.0)} for k, cv in bracket]}
            if len(bracket) == 2 and min(x["ratio"] for x in check["bracket"]) > RISE_RATIO_MAX:
                return {"failure": f"the refined error {new_err:g}/TeV is too small for the declared scan: at the "
                                   f"declared points {bracket[0][0]:g} and {bracket[1][0]:g}/TeV its parabola predicts "
                                   f"a chi2 rise over {RISE_RATIO_MAX:g} times the rise the scan shows (ratios "
                                   + ", ".join(f"{x['ratio']:.3g}" for x in check["bracket"]) + "): a curvature made "
                                   "by chi2 steps on the window's scale (template entries too sparse for the error?)",
                        "cause": "template", "iterations": iterations, "scan_check": check}
            return {"failure": None, "cause": None, "kappa": new_kappa, "err": new_err,
                    "parabola": step["parabola"], "iterations": iterations, "scan_check": check}
        kappa, err = new_kappa, new_err
    return {"failure": f"no stable minimum after {REFINE_ITERATIONS} refinements (the last moved kappa by more than "
                       f"one step, or its error was not within a factor {ERR_AGREEMENT:g} of the window's)",
            "cause": "rounds", "iterations": iterations}


def _parabola(xs, ys):
    """Least-squares y = a x^2 + b x + c through the points (centred for conditioning)."""
    x0 = sum(xs) / len(xs)
    sx = [[(x - x0) ** k for k in (2, 1, 0)] for x in xs]
    m = [[sum(r[i] * r[j] for r in sx) for j in range(3)] for i in range(3)]
    v = [sum(r[i] * y for r, y in zip(sx, ys)) for i in range(3)]
    sol = _solve3(m, v)
    a, bp, cp = sol
    return a, bp - 2 * a * x0, a * x0 * x0 - bp * x0 + cp


def _solve3(m, v):
    a = [row[:] + [v[i]] for i, row in enumerate(m)]
    n = 3
    for c in range(n):
        piv = max(range(c, n), key=lambda r: abs(a[r][c]))
        if abs(a[piv][c]) < 1e-300:
            raise ArithmeticError("the kappa grid points do not determine a parabola")
        a[c], a[piv] = a[piv], a[c]
        for r in range(n):
            if r != c:
                f = a[r][c] / a[c][c]
                a[r] = [x - f * y for x, y in zip(a[r], a[c])]
    return [a[i][n] / a[i][i] for i in range(n)]


# ---------------------------------------------------------------- example


def example_rows(seed, n):
    """SYNTHETIC Z-like pairs: equal leg pT (no Z transverse boost), injected s and delta = +/-0.3/TeV in eta < 0
    and eta >= 0, log-normal pT smearing of 1%."""
    rng = random.Random(seed)
    mz, mmu = _z_mass(), _muon_mass()
    s_true = 1e-3
    out = []
    for _ in range(n):
        e1, e2 = rng.uniform(-2.4, 2.4), rng.uniform(-2.4, 2.4)
        f1 = rng.uniform(-math.pi, math.pi)
        f2 = _wrap_phi(f1 + math.pi)
        p = math.sqrt((mz * mz - 2 * mmu * mmu) / (2 * (math.cosh(e1 - e2) + 1)))  # massless-leg approximation
        q1 = rng.choice((1, -1))
        row = []
        for q, e, f in ((q1, e1, f1), (-q1, e2, f2)):
            d = (0.3 if e >= 0 else -0.3) / 1000.0
            inv = (q / p) / (1 + s_true) + d
            pt = abs(1.0 / inv) * math.exp(rng.gauss(0.0, 0.01))
            row += [q, pt, e, f]
        out.append(row)
    return out


# ---------------------------------------------------------------- CLI


def _umask():
    mask = os.umask(0o022)
    os.umask(mask)
    return mask


def write_atomic(path, text):
    """Write text to path through a temporary file .<name>.<random>.tmp_path in the same folder and os.replace
    (nothing left on failure). The file gets mode 0666 minus the umask (0644 under the usual 022), as open() would
    give; mkstemp's own 0600 is replaced before the rename."""
    target = Path(path)
    fd, tmp_path = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp_path", dir=str(target.parent or Path(".")))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            os.chmod(tmp_path, 0o666 & ~_umask())
            fh.write(text)
        os.replace(tmp_path, str(target))
    except BaseException:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


class JsonArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        print(json.dumps({"tool": TOOL, "status": "rejected", "status_label": DEFAULT_LABEL,
                          "status_labels": [DEFAULT_LABEL], "not_observed": False, "error": message}, indent=1))
        self.print_usage(sys.stderr)
        self.exit(EXIT_BAD_INPUT)


def _ffloat(text):
    try:
        v = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not a number") from None
    if not math.isfinite(v):
        raise argparse.ArgumentTypeError(f"{text!r} is not finite")
    return v


def _check_args(args):
    def pos(v, what):
        if v is not None and not v > 0:
            raise InputError(f"{what} must be > 0")
    if args.cmd == "resonance":
        if (args.reference_sample is None) == (args.reference_mass is None):
            raise InputError("give exactly one of --reference-mass (absolute) and --reference-sample (relative)")
        if args.reference_mass is not None:
            pos(args.reference_mass, "--reference-mass")
            if not args.mass_source or not args.mass_source.strip():
                raise InputError("--reference-mass needs --mass-source (where the reference mass comes from)")
        if args.peak_offset is not None:
            if args.reference_sample is not None:
                raise InputError("--peak-offset applies to the absolute mode only")
            args.peak_offset = (_finite(args.peak_offset[0], "--peak-offset"), args.peak_offset[1])
            if not args.peak_offset[1].strip():
                raise InputError("--peak-offset needs a source")
        pos(args.scale_tolerance, "--scale-tolerance")
        pos(args.sagitta_tolerance, "--sagitta-tolerance")
        if not 0 < args.threshold_fraction < 1:
            raise InputError("--threshold-fraction must be in (0, 1)")
        if not 0 < args.stop_fraction < 1:
            raise InputError("--stop-fraction must be in (0, 1)")
        if args.max_iterations < 1:
            raise InputError("--max-iterations must be >= 1")
        for name, edges, lo, hi in (("--eta-edges", args.eta_edges, -math.inf, math.inf),
                                    ("--phi-edges", args.phi_edges, -math.pi - 1e-9, math.pi + 1e-9)):
            if edges is not None:
                if len(edges) < 2 or any(b <= a for a, b in zip(edges, edges[1:])):
                    raise InputError(f"{name} must be at least two increasing values")
                if edges[0] < lo or edges[-1] > hi:
                    raise InputError(f"{name} must lie in [-pi, pi]")
        if args.peak_window is not None:
            if not 0 < args.peak_window[0] < args.peak_window[1]:
                raise InputError("--peak-window needs 0 < LO < HI (GeV)")
        if args.sagitta_constraint is not None:
            v = _finite(args.sagitta_constraint[0], "--sagitta-constraint value")
            e = _finite(args.sagitta_constraint[1], "--sagitta-constraint error")
            if not e > 0:
                raise InputError("--sagitta-constraint error must be > 0")
            if not args.sagitta_constraint[2].strip():
                raise InputError("--sagitta-constraint needs a source")
            args.sagitta_constraint = (v, e, args.sagitta_constraint[2])
    if args.cmd == "cosmics":
        e = args.edges
        if len(e) < 5 or any(b <= a for a, b in zip(e, e[1:])):
            raise InputError("--edges must be at least five increasing values (1/TeV)")
        if 0.0 not in e or e.index(0.0) < 2 or e.index(0.0) > len(e) - 3:
            raise InputError("--edges must have 0 as an edge with at least two bins on each side")
        g = args.kappa_grid
        if len(g) < 5 or any(b <= a for a, b in zip(g, g[1:])):
            raise InputError("--kappa-grid must be at least five increasing values (1/TeV)")
    if args.cmd in ("resonance", "cosmics"):
        if args.n_min < 1:
            raise InputError("--n-min must be >= 1")
        if args.apply_range is not None and not 0 < args.apply_range[0] < args.apply_range[1]:
            raise InputError("--apply-range needs 0 < LO < HI (GeV)")
    if getattr(args, "out", None):
        parent = Path(args.out).resolve().parent
        if not parent.is_dir():
            raise InputError(f"--out: folder {parent} does not exist")
        if Path(args.out).is_dir():
            raise InputError("--out is a folder")


def build_parser():
    ap = JsonArgumentParser(description="Muon momentum-scale fit: scale and sagitta biases from resonance pairs; "
                            "curvature offset from the cosmics endpoint method.")
    sub = ap.add_subparsers(dest="cmd", parser_class=JsonArgumentParser)
    help_status = ("status label of the inputs, added to the sticky labels they carry (never replacing them; an "
                   "upgrading label on such an input is rejected)")
    rs = sub.add_parser("resonance", help="scale and per-region sagitta from opposite-charge resonance pairs")
    rs.add_argument("pairs", help="pairs CSV: q1,pt1,eta1,phi1,q2,pt2,eta2,phi2[,weight]")
    rs.add_argument("--reference-mass", type=_ffloat, help="absolute mode: the reference mass in GeV")
    rs.add_argument("--mass-source", help="absolute mode: where the reference mass comes from")
    rs.add_argument("--peak-offset", nargs=2, metavar=("DM", "SOURCE"),
                    help="absolute mode: reconstructed estimator minus pole mass (GeV) from simulation, and its source")
    rs.add_argument("--reference-sample", help="relative mode: simulated pairs CSV (same columns)")
    rs.add_argument("--eta-edges", type=_ffloat, nargs="+", help="eta region edges (default one region)")
    rs.add_argument("--phi-edges", type=_ffloat, nargs="+", help="phi region edges in [-pi, pi] (default one)")
    rs.add_argument("--scale-per-region", action="store_true", help="one scale per region instead of a common one")
    rs.add_argument("--peak-window", type=_ffloat, nargs=2, metavar=("LO", "HI"),
                    help="keep pairs whose uncorrected mass is in [LO, HI] GeV")
    rs.add_argument("--n-min", type=int, default=50, help="fewest legs per region (default 50)")
    rs.add_argument("--scale-tolerance", type=_ffloat, required=True, help="tolerance of s (declared, no default)")
    rs.add_argument("--sagitta-tolerance", type=_ffloat, required=True,
                    help="tolerance of delta in 1/TeV (declared, no default)")
    rs.add_argument("--threshold-fraction", type=_ffloat, required=True,
                    help="a scaled eigenvalue below this fraction of the largest is a free mode (no default)")
    rs.add_argument("--sagitta-constraint", nargs=3, metavar=("VALUE", "ERROR", "SOURCE"),
                    help="Gaussian constraint on the common sagitta (1/TeV), e.g. from the cosmics subcommand")
    rs.add_argument("--stop-fraction", type=_ffloat, default=0.01,
                    help="stop when every update is below this fraction of its uncertainty (default 0.01)")
    rs.add_argument("--max-iterations", type=int, default=50, help="most Gauss-Newton iterations (default 50)")
    rs.add_argument("--covariance", action="store_true", help="include the covariance matrix")
    cs = sub.add_parser("cosmics", help="curvature offset kappa from the cosmics endpoint method")
    cs.add_argument("data", help="data CSV: q,pt[,weight]")
    cs.add_argument("--template", required=True, help="simulated muons CSV: q,pt[,weight], no bias")
    cs.add_argument("--edges", type=_ffloat, nargs="+", required=True, help="q/pT bin edges in 1/TeV (0 an edge)")
    cs.add_argument("--kappa-grid", type=_ffloat, nargs="+", required=True, help="kappa values in 1/TeV (>= 5)")
    cs.add_argument("--n-min", type=int, default=50, help="fewest data muons per charge sign (default 50)")
    for sp in (rs, cs):
        sp.add_argument("--apply-range", type=_ffloat, nargs=2, metavar=("LO", "HI"),
                        help="pT range (GeV) the result will be applied to; outside the anchors: extrapolated")
        sp.add_argument("--out", help="also write the JSON report here (atomically)")
        add_status_argument(sp, default=None, help_text=help_status)
    ex = sub.add_parser("example", help="write a seeded synthetic resonance-pair CSV")
    ex.add_argument("--out", required=True, help="CSV to write")
    ex.add_argument("--seed", type=int, default=1, help="random seed (default 1)")
    ex.add_argument("--pairs", type=int, default=4000, help="number of pairs (default 4000)")
    return ap


def main(argv=None):
    ap = build_parser()
    args = ap.parse_args(argv)
    if not args.cmd:
        ap.print_help()
        return EXIT_BAD_INPUT
    report = {"tool": TOOL, "label": LABEL, "command": args.cmd}
    if args.cmd == "example":
        report.update(status_label="synthetic", status_labels=["synthetic"], not_observed=True)
        try:
            if args.pairs < 10:
                raise InputError("--pairs must be >= 10")
            _check_args(args)
            rows = example_rows(args.seed, args.pairs)
            lines = ["# SYNTHETIC example pairs written by momentum_scale_fit.py example",
                     "# status_label: synthetic", "# status_labels: synthetic", "# not_observed: true",
                     f"# example_truth: s = 0.001; delta = -0.3/TeV for eta < 0 and +0.3/TeV for eta >= 0; "
                     f"seed {args.seed}; 1% log-normal pT smearing; equal leg pT",
                     "q1,pt1,eta1,phi1,q2,pt2,eta2,phi2"]
            lines += [",".join(repr(x) for x in r) for r in rows]
            write_atomic(args.out, "\n".join(lines) + "\n")
        except (InputError, OSError) as e:
            report.update(status="rejected", error=str(e))
            print(json.dumps(report, indent=1))
            return EXIT_BAD_INPUT
        report.update(status="written", out=str(args.out), seed=args.seed, pairs=args.pairs,
                      next=f"momentum_scale_fit.py resonance {args.out} --reference-mass {_z_mass()} --mass-source "
                           "\"PDG 2026 (core.constants)\" --eta-edges -2.4 0 2.4 --scale-tolerance 1e-4 "
                           "--sagitta-tolerance 0.05 --threshold-fraction 1e-4")
        print(json.dumps(report, indent=1))
        return exit_code("written")
    found = []
    set_labels(report, args.status, [])
    try:
        _check_args(args)
        try:
            if args.cmd == "resonance":
                out = run_resonance(args, found)
            else:
                out = run_cosmics(args, found)
        finally:
            carried = [x for x in STICKY_LABELS if x in found]
            set_labels(report, None, carried)  # kept if --status upgrades
        set_labels(report, args.status, carried)
        report.update(out)
        report["status_set"] = [report["status"]] + list(report.get("flags", []))
        if report["status"] == "not-converged":
            report["error"] = "not converged: " + "; ".join(report.get("reasons") or ["see reasons"])
        text = json.dumps(report, indent=1, allow_nan=False)
    except (InputError, ArithmeticError, ValueError, OverflowError) as e:
        msg = str(e) if isinstance(e, InputError) else f"numerical range: {type(e).__name__}: {e}"
        if getattr(e, "carried", None) is not None:
            set_labels(report, None, e.carried)
        bad = {"tool": TOOL, "label": LABEL, "command": args.cmd, "status": "rejected", "error": msg,
               "status_label": report["status_label"], "status_labels": report["status_labels"],
               "not_observed": report["not_observed"]}
        print(json.dumps(bad, indent=1))
        return EXIT_BAD_INPUT
    if args.out:
        try:
            write_atomic(args.out, text + "\n")
        except OSError as e:
            bad = {"tool": TOOL, "label": LABEL, "command": args.cmd, "status": "rejected",
                   "error": f"cannot write --out: {e}", "status_label": report["status_label"],
                   "status_labels": report["status_labels"], "not_observed": report["not_observed"]}
            print(json.dumps(bad, indent=1))
            return EXIT_BAD_INPUT
    print(text)
    return exit_code(report["status"])


if __name__ == "__main__":
    sys.exit(main())

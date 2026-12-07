# Measurement of the antiproton-to-proton flux ratio between 1 and 450 GV (draft; synthetic, fictitious detector)

## 1 Introduction
Antiprotons in cosmic rays are produced mainly in collisions of cosmic-ray protons and helium with the interstellar
gas. Their flux relative to protons tests models of cosmic-ray propagation and can constrain additional sources
[CIT-1, CIT-2]. This paper presents a measurement of the antiproton-to-proton flux ratio from 1 to 450 GV with a
magnetic spectrometer operated for five years in low Earth orbit (Section 2).

## 2 Detector and data
The spectrometer combines a silicon tracker in a permanent magnet (maximum detectable rigidity 1.1 TV for protons),
a time-of-flight system and an electromagnetic calorimeter (Section 3 of [CIT-3]). The data were collected from
2020 to 2025; 4.1 x 10^5 antiproton candidates pass the selection described in Section 3.

## 3 Analysis
Events are required to have a downward-going track with |Z| = 1 and a rigidity measured in the tracker. Antiprotons
are separated from electrons with the calorimeter shower shape and from charge-confused protons with a track-quality
classifier. The antiproton signal is extracted in each rigidity bin with a template fit to the classifier output.

The ratio of acceptances for antiprotons and protons is taken from simulation. The geomagnetic cutoff is handled by
using only events with rigidity above 1.2 times the maximum Störmer cutoff at the location of the measurement.
The correction for charge confusion assumes that the rigidity resolution function is symmetric in 1/R; this was
verified with test-beam data only above 20 GV, where the template fit uncertainty dominates. Below 20 GV we have
no verification of the symmetric-resolution assumption, and the charge-confusion correction there (up to 8 % of the
signal) is applied without an assigned systematic uncertainty; a dedicated study is planned. Figure 2 shows the
charge-confusion fraction versus rigidity.

Systematic uncertainties include the template shape (2-6 %), the acceptance ratio (1.5-3 %), the cutoff selection
(below 1 % above 3 GV) and the charge-confusion correction above 20 GV (1-4 %). They are listed in Table 1.

## 4 Results
The antiproton-to-proton flux ratio is shown in Figure 3 and listed in Table 2. Between 60 and 450 GV the ratio is
independent of rigidity within uncertainties: a constant fit gives (1.86 +/- 0.05) x 10^-4 with chi^2/ndf = 9.8/11.
Below 10 GV the ratio rises with rigidity, from (0.61 +/- 0.04) x 10^-4 at 1.5 GV to (1.62 +/- 0.06) x 10^-4 at
10 GV. The statistical uncertainty dominates above 200 GV; the template systematic dominates below 60 GV.

## 5 Discussion
The rigidity independence of the ratio above 60 GV is not expected for purely secondary production with the
propagation parameters of [CIT-4], which predict a ratio falling by about 20 % between 60 and 450 GV; with the
alternative parameter set of [CIT-5] the prediction is flatter and compatible with our data (Figure 4). Below
10 GV, the measured rise is steeper than the secondary prediction of [CIT-4] by 15 % at 5 GV, which suggests either
a harder low-energy injection spectrum or a contribution from an additional source of low-energy antiprotons.
At 5 GV the excess over the prediction amounts to 3.2 standard deviations when the statistical and systematic
uncertainties of Table 1 are added in quadrature. Solar modulation affects this region; we used the force-field
approximation with the modulation potential from the simultaneous proton flux.

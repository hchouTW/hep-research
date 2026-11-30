# References (Annotated, by Detector Family and Topic)

Annotated sources for the hep-detector references. Citation format used throughout:
author(s), title, venue volume (year) pages, then a persistent identifier: a DOI
(resolve at `https://doi.org/<DOI>`) or, where none exists, a stable URL.

**Verification status (2026-09-20).** Every journal article and book below was matched
against the Crossref registry by title, first-author surname, venue, volume, pages, and year,
and its DOI is given as returned by Crossref. Every URL was checked to return HTTP 200.
One first-author initial (Grupen) was corrected on 2026-10-13 after review.
Not verified: that each work supports the specific use noted in its annotation (this
was written from knowledge of the works, not by re-reading them), and DOI/URL
availability can change over time. The document makes no detector-specific performance
claim, so none of these is cited for a number; if a performance value is quoted
downstream, cite the apparatus's own technical design report or official performance
paper (name, configuration, phase space, conditions), which are deliberately not listed
here because they are experiment-specific. Prefer primary sources for technical claims;
the textbooks are for principles.

Split files (same format; apparatus sources inside example blocks): [in-situ calibration and alignment](detector-principles-bibliography-calibration.md), [particle identification reference PDFs](detector-principles-bibliography-particle-identification.md), [radiation damage and ageing](detector-principles-bibliography-radiation.md), [calorimeter cluster reconstruction](detector-principles-bibliography-calorimetry.md), [muon systems](detector-principles-bibliography-muon-systems.md), [transition radiation](detector-principles-bibliography-transition-radiation.md).

## General and cross-cutting

- **Particle Data Group reviews**: F. Takahashi et al. (Particle Data Group), Review of Particle Physics, Int. J. Mod.
  Phys. A 41 (2026) 2630011, DOI 10.1142/S0217751X26300115 (the 2026 edition; check <https://pdg.lbl.gov/> for a
  newer edition before citing). Its chapters were read 2026-11-29:
  *Passage of particles through matter* (<https://pdg.lbl.gov/2026/reviews/rpp2026-rev-passage-particles-matter.pdf>),
  *Particle detectors at accelerators* (<https://pdg.lbl.gov/2026/reviews/rpp2026-rev-particle-detectors-accel.pdf>),
  *Particle detectors for non-accelerator physics* (<https://pdg.lbl.gov/2026/reviews/rpp2026-rev-particle-detectors-non-accel.pdf>),
  *Statistics* (<https://pdg.lbl.gov/2026/reviews/rpp2026-rev-statistics.pdf>). Locators marked RPP 2024 or 2025
  refer to the printed edition, S. Navas et al. (Particle Data Group), Phys. Rev. D 110 (2024) 030001, DOI
  10.1103/PhysRevD.110.030001, and its 2025 web updates (read 2026-10-14 for the hep-detector audit corrections). Standard
  reference for Bethe-Bloch, Highland, radiation and interaction lengths, Cherenkov and
  transition radiation, detector resolution parameterizations, and statistical
  terminology ([core detector equations](core-detector-equations.md), [signal formation and readout](signal-formation-and-readout.md), [tracking and vertexing](tracking-and-vertexing.md), [particle identification](particle-identification.md), [cherenkov imaging variants and photosensors](cherenkov-imaging-variants-and-photosensors.md), [calorimetry ecal hcal](calorimetry-ecal-hcal.md), [performance metrics and residual diagnostics](performance-metrics-and-residual-diagnostics.md)). Particle masses and properties for PID
  calculations come from the PDG listings.
- W. R. Leo, *Techniques for Nuclear and Particle Physics Experiments*, 2nd ed.
  (Springer, 1994), DOI 10.1007/978-3-642-57920-2. Textbook: interaction with matter, signal formation, electronics.
- C. Grupen and B. Shwartz, *Particle Detectors*, 2nd ed. (Cambridge University Press,
  2008), DOI 10.1017/CBO9780511534966. Textbook covering nearly all detector families in this study.
- F. Sauli, *Gaseous Radiation Detectors: Fundamentals and Applications* (Cambridge
  University Press, 2014), DOI 10.1017/CBO9781107337701. Gas detectors, drift, diffusion, gain, micro-pattern devices.

## Signal formation, energy loss, fluctuations ([signal formation and readout](signal-formation-and-readout.md))

- H. Bichsel, "Straggling in thin silicon detectors", Rev. Mod. Phys. 60 (1988) 663-699, DOI 10.1103/RevModPhys.60.663.
  Landau/Vavilov-type fluctuations in thin layers.
- V. L. Highland, "Some practical remarks on multiple scattering", Nucl. Instrum.
  Methods 129 (1975) 497-499, DOI 10.1016/0029-554X(75)90743-0; G. R. Lynch and O. I. Dahl, "Approximations to multiple
  Coulomb scattering", Nucl. Instrum. Methods B58 (1991) 6-10, DOI 10.1016/0168-583X(91)95671-Y. Origin of the Highland
  approximation; the PDG review gives the current form.

## Tracking, vertexing, alignment ([calibration and alignment](calibration-and-alignment.md), [tracking and vertexing](tracking-and-vertexing.md), [gaseous and specialized tracking technologies](gaseous-and-specialized-tracking-technologies.md), [muon systems](muon-systems.md))

- R. Fruhwirth, "Application of Kalman filtering to track and vertex fitting", Nucl.
  Instrum. Methods A262 (1987) 444-450, DOI 10.1016/0168-9002(87)90887-4. The Kalman track/vertex fit.
- V. Blobel, "Software alignment for tracking detectors", Nucl. Instrum. Methods A566
  (2006) 5-13, DOI 10.1016/j.nima.2006.05.157. Track-based alignment, global/local parameters, weak modes.
- W. Blum, W. Riegler and L. Rolandi, *Particle Detection with Drift Chambers*, 2nd
  ed. (Springer, 2008), DOI 10.1007/978-3-540-76684-1. Drift chambers, time-to-distance relation, diffusion, resolution.
- F. Sauli, "GEM: a new concept for electron amplification in gas detectors", Nucl.
  Instrum. Methods A386 (1997) 531-534, DOI 10.1016/S0168-9002(96)01172-2. GEM.
- Y. Giomataris, P. Rebourgeard, J. P. Robert and G. Charpak, "MICROMEGAS: a
  high-granularity position-sensitive gaseous detector for high particle-flux
  environments", Nucl. Instrum. Methods A376 (1996) 29-35, DOI 10.1016/0168-9002(96)00175-1. Micromegas.
- R. Santonico and R. Cardarelli, "Development of resistive plate counters", Nucl.
  Instrum. Methods 187 (1981) 377-380, DOI 10.1016/0029-554X(81)90363-3. RPC. The multi-gap
  variant: E. Cerron Zeballos et al., "A new type of resistive plate chamber: the
  multigap RPC", Nucl. Instrum. Methods A374 (1996) 132-135,
  DOI 10.1016/0168-9002(96)00158-1.
- <!-- example: apparatus source -->CMS Collaboration (S. Chatrchyan et al.), "Description and performance of track and primary-vertex reconstruction with the CMS tracker", JINST 9 (2014) P10009, DOI 10.1088/1748-0221/9/10/P10009 (arXiv:1405.6569v2). Read 2026-11-17 to 2026-11-21, secs. 3.1-3.2, 4.1: pixel and strip hit reconstruction, end-pixel estimator, templates. Read 2026-11-17 and 2026-11-22 for [track fit extensions and material mapping](track-fit-extensions-and-material-mapping.md), secs. 2, 4.3, 4.5.1 and 6.1-6.1.2, pp. 6, 21-26 and 50-51: material imaged by nuclear-interaction and conversion vertices, propagation in the measured field, Gaussian-sum filter electron tracks, adaptive primary-vertex fit and its weighted degrees of freedom, split-vertex resolution and vertex efficiency.<!-- /example -->
- <!-- example: apparatus source -->ATLAS Collaboration (G. Aad et al.), "A neural network clustering algorithm for the ATLAS silicon pixel detector", JINST 9 (2014) P09009, DOI 10.1088/1748-0221/9/09/P09009 (arXiv:1406.7690v1). Read 2026-11-17 to 2026-11-21, abstract, secs. 1, 2, 4.1: pixel clustering and splitting.<!-- /example -->
- <!-- example: apparatus source -->R. Leboucher et al. (Belle II SVD Collaboration), "Measurement of the cluster position resolution of the Belle II Silicon Vertex Detector", Nucl. Instrum. Methods A 1033 (2022) 166746, DOI 10.1016/j.nima.2022.166746 (arXiv:2209.03006v1). Read 2026-11-17 to 2026-11-21, secs. 1-3, Tables 1-3: strip resolution versus incidence angle.<!-- /example -->
- <!-- example: apparatus source -->K. Adamczyk et al. (Belle II SVD Collaboration), "The design, construction, operation and performance of the Belle II silicon vertex detector", JINST 17 (2022) P11042, DOI 10.1088/1748-0221/17/11/P11042 (arXiv:2201.09824v2). Read 2026-11-17 to 2026-11-21, sec. 8.2.2 with table 23: cluster position by size, uncertainty scale factors.<!-- /example -->
- <!-- example: apparatus source -->L. A. T. Bauerdick et al. (ZEUS MVD), "Beam test of silicon strip sensors for the ZEUS micro vertex detector", Nucl. Instrum. Methods A 501 (2003) 340-358, DOI 10.1016/S0168-9002(03)00619-3 (arXiv:hep-ex/0212037v1). Read 2026-11-17 to 2026-11-21, abstract, secs. 1, 5, 7: eta correction, head-tail.<!-- /example -->
- <!-- example: apparatus source -->M. Aleppo (for the ATLAS Pixel Collaboration), "A measurement of Lorentz angle of radiation-hard pixel sensors", Nucl. Instrum. Methods A 465 (2000) 108-111, DOI 10.1016/S0168-9002(01)00364-3 (arXiv:physics/0012050v1). Read 2026-11-17 to 2026-11-21, secs. 1-3, Table 1: Lorentz angle from the cluster-size minimum.<!-- /example -->
- <!-- example: apparatus source -->R. Qiao et al. (DAMPE), "Charge reconstruction study of the DAMPE Silicon-Tungsten Tracker with ion beams", Nucl. Instrum. Methods A, DOI 10.1016/j.nima.2018.01.007 (arXiv:1705.09791v1). Read 2026-11-17 to 2026-11-21, secs. 3.2.3-3.4: cluster charge with ions, electronics saturation.<!-- /example -->
- <!-- example: apparatus source -->R. Qiao et al. (DAMPE), "A new charge reconstruction algorithm for the DAMPE silicon microstrip detector", arXiv:1712.08011v1 (2017), no journal reference. Read 2026-11-17 to 2026-11-21, secs. 2-4: charge versus impact position and angle, charge-sharing model, ion test beam.<!-- /example -->
- <!-- example: apparatus source -->A. Tykhonov et al. (DAMPE Collaboration), "Internal alignment and position resolution of the silicon tracker of DAMPE determined with orbit data", Nucl. Instrum. Methods A 893 (2018) 43-56, DOI 10.1016/j.nima.2018.02.105 (arXiv:1712.02739v2). Read 2026-11-17 to 2026-11-21, secs. 4.1, 6.1-6.2: flight clustering, splitting, path-corrected cluster charge, resolution. Read 2026-11-17 and 2026-11-22 for [track fit extensions and material mapping](track-fit-extensions-and-material-mapping.md), secs. 4.2, 6-6.1 and 8, pp. 5, 9-10 and 23: track finding, unbiased residuals of high-energy tracks, effective resolution including projection errors.<!-- /example -->
- <!-- example: apparatus source -->D. Miao et al., "A telescope system for charge and position measurement of high energy nuclei", Nucl. Instrum. Methods A, DOI 10.1016/j.nima.2026.171778 (arXiv:2603.25080v1). Read 2026-11-17 to 2026-11-21, secs. 2-6: eta versus Z, BDT charge, truncated mean.<!-- /example -->
- <!-- example: apparatus source -->D. Miao et al., "Beam test characterization of silicon microstrip detector flight-model ladders for the AMS-02 upgrade", arXiv:2603.25085v1 (2026), no journal reference. Read 2026-11-17 to 2026-11-21, secs. 2-4.3: cluster size and resolution versus angle.<!-- /example -->

## Front-end electronics and signal processing ([front-end electronics and signal processing](front-end-electronics-and-signal-processing.md))

Entries in this section were matched against Crossref on 2026-10-13, with the same
criteria as above.

- W. Shockley, "Currents to conductors induced by a moving point charge", J. Appl. Phys.
  9 (1938) 635-636, DOI 10.1063/1.1710367. Induced current on electrodes (with Ramo).
- S. Ramo, "Currents induced by electron motion", Proc. IRE 27 (1939) 584-585,
  DOI 10.1109/JRPROC.1939.228757. Weighting-field form of signal induction.
- V. Radeka, "Low-noise techniques in detectors", Annu. Rev. Nucl. Part. Sci. 38 (1988)
  217-277, DOI 10.1146/annurev.ns.38.120188.001245. Series, parallel and `1/f` noise,
  shaping and the noise optimum.
- H. Spieler, *Semiconductor Detector Systems* (Oxford University Press, 2005),
  DOI 10.1093/acprof:oso/9780198527848.001.0001. Textbook: signal formation, front-end
  electronics, noise, shaping, timing, and system design.
- W. E. Cleland and E. G. Stern, "Signal processing considerations for liquid ionization
  calorimeters in a high rate environment", Nucl. Instrum. Methods A338 (1994) 467-497,
  DOI 10.1016/0168-9002(94)91332-3. Optimal filtering of sampled pulses with pileup noise.
- S. O. Rice, "Mathematical analysis of random noise", Bell Syst. Tech. J. 23 (1944)
  282-332, DOI 10.1002/j.1538-7305.1944.tb00874.x. Level-crossing rate of Gaussian noise
  (noise-hit rate above a threshold).
- S. Vinogradov, "Analytical models of probability distribution and excess noise factor of
  solid state photomultiplier signals with crosstalk", Nucl. Instrum. Methods A695 (2012)
  247-251, DOI 10.1016/j.nima.2011.11.086. Borel branching model of SiPM optical crosstalk.
- <!-- example: apparatus source -->C. Adams et al. (MicroBooNE), "Ionization electron signal processing in single phase
  LArTPCs. Part I. Algorithm description and quantitative evaluation with MicroBooNE
  simulation", JINST 13 (2018) P07006, DOI 10.1088/1748-0221/13/07/P07006. Deconvolution
  of induction and collection signals in a LAr TPC. <!-- /example -->
- M. Moll, "Displacement damage in silicon detectors for high energy physics", IEEE Trans.
  Nucl. Sci. 65 (2018) 1561-1582, DOI 10.1109/TNS.2018.2819506. Leakage current, depletion
  voltage and trapping after irradiation.
- V. T. Jordanov and G. F. Knoll, "Digital synthesis of pulse shapes in real time for high
  resolution radiation spectroscopy", Nucl. Instrum. Methods A345 (1994) 337-345 (title,
  volume and pages read from the article's first page, University of Michigan Deep Blue
  copy, 2026-10-25; DOI not checked). Recursive trapezoidal and triangular digital shaping;
  flat tops against ballistic deficit and trapping.
<!-- example: source citations (experiments named as the source of a general method) -->
- M. Aharrouche et al., "Response uniformity of the ATLAS liquid argon electromagnetic
  calorimeter", Nucl. Instrum. Methods A 582 (2007) 429, arXiv:0709.1094 (read 2026-10-25). Optimal
  filtering coefficients from the pulse shape, its derivative and the pedestal-run noise
  autocorrelation by Lagrange multipliers.
- N. Nikiforou for the ATLAS Collaboration, "Performance of the ATLAS liquid argon
  calorimeter after three years of LHC operation and plans for a future upgrade",
  arXiv:1306.6756v2 (full text read 2026-10-25). Cell energy from samples with the ramp, the DAC
  calibration and the physics-to-calibration pulse ratio `M_phys/M_cali` (sec. II-C).
- G. Aad et al., "Readiness of the ATLAS liquid argon calorimeter for LHC collisions",
  arXiv:0912.2642v4 (sec. 3.1.2, pp. 16-17, read in the full text 2026-10-25; journal
  reference not checked). Cell energy reconstruction (eq. 5); `M_phys/M_cali` as the ratio of the
  responses to calibration and ionization pulses of the same input current.
<!-- /example -->
- J. Apostolakis et al., "HEP Software Foundation Community White Paper Working Group -
  Detector Simulation", arXiv:1803.04165 (read 2026-10-25). Zero-bias overlay against
  premixing; non-zero-suppressed samples and nonlinear signal addition as the overlay's
  difficulties.
- J. P. Nolan, "Numerical calculation of stable densities and distribution functions",
  Commun. Statist. Stochastic Models 13 (1997) 759-774, DOI 10.1080/15326349708807450
  (matched against Crossref, 2026-10-25). The integral representation used for the Landau
  density and distribution function in `frontend_response.py` (Landau = stable law
  `alpha = 1`, `beta = 1`, scale `pi/2`).
- P. Žugec et al., "Pulse processing routines for neutron time-of-flight data", Nucl. Instrum. Methods A 812 (2016)
  134-144, DOI 10.1016/j.nima.2015.12.054, arXiv:1601.04512v1 (read 2026-11-18). Template fit with the pulse time
  free (the template shifted along the trace) and subtraction of each fitted pulse before the next, for pileup at
  random separations (secs. 4.1 and 4.3); baseline distortion locked to the beam pulse (sec. 3.4).

## Timing detectors ([timing detectors](timing-detectors.md))

- <!-- example: apparatus source -->ALICE Collaboration, "Determination of the event collision time with the ALICE
  detector at the LHC", Eur. Phys. J. Plus 132 (2017) 99, DOI 10.1140/epjp/i2017-11279-1 (arXiv v2 read). Event
  time from the TOF tracks by chi2 over mass hypotheses, leaving out the track under test; start counter; fallback
  to the bunch crossing (secs. 4-4.3). <!-- /example -->
- <!-- example: apparatus source -->ANTARES Collaboration, "Time Calibration of the ANTARES Neutrino Telescope",
  Astropart. Phys. 34 (2011) 539-549, DOI 10.1016/j.astropartphys.2010.12.004 (arXiv v1 read). Clock
  distribution with round-trip delays and in-situ optical beacons; relative versus absolute time (secs. 1, 3,
  4.2). <!-- /example -->
- <!-- example: apparatus source -->D. Campana et al., "Capability of the PAMELA Time-Of-Flight to identify light
  nuclei: results from a beam test calibration", Nucl. Instrum. Methods A 598 (2009) 696-701, DOI 10.1016/j.nima.2008.10.014
  (arXiv v1 read). Walk correction and resolution versus charge; flight time without an external start
  (sec. 4). <!-- /example -->
- <!-- example: apparatus source -->E. P. Segarra et al., "The CLAS12 Backward Angle Neutron Detector (BAND)", Nucl.
  Instrum. Methods A 978 (2020) 164356, DOI 10.1016/j.nima.2020.164356 (arXiv:2004.10339v1 read). Neutron time of flight per
  path length; photon-peak offsets; out-of-time beam bunches (secs. 3.2.1-3.2.3). <!-- /example -->
- <!-- example: apparatus source -->F. Carnesecchi (ALICE Collaboration), "Performance of the ALICE Time-Of-Flight
  detector at the LHC", JINST 14 (2019) C06023, DOI 10.1088/1748-0221/14/06/C06023 (arXiv v1 read). MRPC time
  budget, slewing calibration with time over threshold, track-to-hit matching window (sec. 3). <!-- /example -->
- <!-- example: apparatus source -->I. Deppner and N. Herrmann (CBM Collaboration), "The CBM Time-of-Flight system",
  JINST 14 (2019) C09020, DOI 10.1088/1748-0221/14/09/C09020 (arXiv v1 read). MRPC electrode glass chosen by the
  local flux; free-streaming calibration and space-time association with reference tracks (secs. 2-2.3). <!-- /example -->
- <!-- example: apparatus source -->J. A. Pavon-Rodriguez et al., "Characterisation of the neutron beam in the
  n_TOF-EAR2 experimental area at CERN following the spallation target upgrade", Eur. Phys. J. A 61 (2025) 277,
  DOI 10.1140/epja/s10050-025-01727-x (arXiv v2 read; the same title). Gamma-flash start, neutron energy with an effective
  moderation path, simulated resolution function validated on resonances (secs. 4.1, 6). <!-- /example -->
- <!-- example: apparatus source -->J. Mayer et al., "Classical and Machine Learning Methods for Event Reconstruction in
  NeuLAND", Nucl. Instrum. Methods A 1013 (2021) 165666, DOI 10.1016/j.nima.2021.165666 (arXiv v1 read).
  Digitization to the data's calibration and event building in a short time window; space-time clustering of
  hits within an event (secs. 3.1, 3.3). <!-- /example -->
- <!-- example: apparatus source -->M. Duranti et al., "Opportunities of Si-microstrip LGAD for next-generation space
  detectors", J. Phys. Conf. Ser. 2374 (2022) 012046, DOI 10.1088/1742-6596/2374/1/012046 (INSPIRE 2613721). LGAD strips for space:
  power per channel, hit times separating calorimeter backsplash (secs. 1-2). <!-- /example -->
- <!-- example: apparatus source -->V. Bindi et al. (AMS TOF Collaboration), "The AMS-02 Time of Flight System. Final
  Design", Proc. 28th International Cosmic Ray Conference (Tsukuba, 2003), <https://arxiv.org/abs/hep-ex/0305074v1>.
  Up- versus down-going from the flight time; time resolution versus nuclear charge in an ion beam (secs. 2-3). <!-- /example -->
- <!-- example: apparatus source -->W.-J. Lin et al., "Plastic scintillation detectors for precision time-of-flight
  measurements of relativistic heavy ions", Chin. Phys. C 41 (2017) 066001, DOI 10.1088/1674-1137/41/6/066001 (arXiv
  v1 read). Walk and position corrections of two-ended counters; scintillator thickness and photon number
  (secs. 1, 3.1). <!-- /example -->
- G. Pellegrini et al., "Technology developments and first measurements of Low Gain
  Avalanche Detectors (LGAD) for high energy physics applications", Nucl. Instrum.
  Methods A765 (2014) 12-16, DOI 10.1016/j.nima.2014.06.008. LGAD.
- H. F.-W. Sadrozinski, A. Seiden and N. Cartiglia, "4D tracking with ultra-fast
  silicon detectors", Rep. Prog. Phys. 81 (2018) 026101 (published online 2017), DOI 10.1088/1361-6633/aa94d3.
  Ultra-fast silicon and timing
  in trackers, including radiation effects.

## Cherenkov, RICH, DIRC/TOP, TRD, ionization PID, photosensors ([particle identification](particle-identification.md), [cherenkov imaging variants and photosensors](cherenkov-imaging-variants-and-photosensors.md))

- T. Ypsilantis and J. Seguinot, "Theory of ring imaging Cherenkov counters", Nucl.
  Instrum. Methods A343 (1994) 30-51, DOI 10.1016/0168-9002(94)90532-0. RICH principles, resolution terms.
<!-- example: experiment-specific illustration -->
- I. Adam et al. (BaBar DIRC), "The DIRC particle identification system for the BaBar
  experiment", Nucl. Instrum. Methods A538 (2005) 281-357, DOI 10.1016/j.nima.2004.08.129. DIRC principle and a worked
  implementation; TOP is the time-of-propagation extension of the same idea.
<!-- /example -->
- B. Dolgoshein, "Transition radiation detectors", Nucl. Instrum. Methods A326 (1993)
  434-469, DOI 10.1016/0168-9002(93)90846-A. TRD principles and electron/hadron separation.
- Hamamatsu Photonics, *Photomultiplier Tubes: Basics and Applications* (manufacturer
  handbook, 4th ed.; no DOI; PDF at
  <https://www.hamamatsu.com/content/dam/hamamatsu-photonics/sites/documents/99_SALES_LIBRARY/etd/PMT_handbook_v4E.pdf>;
  PMT gain, timing, noise). F. Acerbi and S. Gundacker, "Understanding and
  simulating SiPMs", Nucl. Instrum. Methods A926 (2019) 16-35, DOI 10.1016/j.nima.2018.11.118. SiPM dark counts, crosstalk,
  afterpulsing.

## Calorimetry ([calorimetry ecal hcal](calorimetry-ecal-hcal.md))

- C. W. Fabjan and F. Gianotti, "Calorimetry for particle physics", Rev. Mod. Phys. 75
  (2003) 1243-1286, DOI 10.1103/RevModPhys.75.1243. Sampling and homogeneous calorimeters, resolution terms, hadronic
  response, compensation.
- R. Wigmans, *Calorimetry: Energy Measurement in Particle Physics*, 2nd ed. (Oxford
  University Press, 2017), DOI 10.1093/oso/9780198786351.001.0001. Non-compensation, dual readout, hadronic shower physics.
- M. A. Thomson, "Particle flow calorimetry and the PandoraPFA algorithm", Nucl.
  Instrum. Methods A611 (2009) 25-40, DOI 10.1016/j.nima.2009.09.009. Particle flow, confusion term.
- D. E. Groom, "Energy flow in a hadronic cascade: Application to hadron calorimetry", Nucl. Instrum. Methods A 572
  (2007) 633-653, DOI 10.1016/j.nima.2006.11.070, arXiv:physics/0605164v4 (read 2026-11-18). Power law in the mean
  hadronic fraction and pi/e = 1 - (1 - h/e)(E/E0)^(m-1) (eqs. 1 and 7); fits fix only m and (1 - h/e)E0^(1-m); pi
  and proton responses differ for the same h/e (sec. 4).

## Noble-liquid, neutrino, rare-event detectors ([noble liquid neutrino and rare event detectors](noble-liquid-neutrino-and-rare-event-detectors.md))

- E. Aprile and T. Doke, "Liquid xenon detectors for particle physics and
  astrophysics", Rev. Mod. Phys. 82 (2010) 2053-2097, DOI 10.1103/RevModPhys.82.2053. Scintillation, ionization,
  recombination, anticorrelation, noble-liquid detectors.
- The PDG non-accelerator detector review above covers neutrino, dark-matter, and
  cryogenic detectors at the level used here.

## Astroparticle systems ([extensive air showers](extensive-air-showers.md), [ground based detection arrays](ground-based-detection-arrays.md), [imaging atmospheric cherenkov](imaging-atmospheric-cherenkov.md), [neutrino astronomy](neutrino-astronomy.md), [space based direct detection](space-based-direct-detection.md))

- T. K. Gaisser, R. Engel and E. Resconi, *Cosmic Rays and Particle Physics*, 2nd ed.
  (Cambridge University Press, 2016), DOI 10.1017/CBO9781139192194. Air showers, atmospheric and detection techniques.
- M. S. Longair, *High Energy Astrophysics*, 3rd ed. (Cambridge University Press,
  2011), DOI 10.1017/CBO9780511778346. Astrophysical context.
- T.-P. Li and Y.-Q. Ma, "Analysis methods for results in gamma-ray astronomy",
  Astrophys. J. 272 (1983) 317-324, DOI 10.1086/161295. ON/OFF significance.

<!-- example: source citation (experiment named as the source of a general method or number) -->
- **Read 2026-10-14 for the hep-detector audit** (astroparticle corrections): Dawson for the Pierre Auger
  Collaboration, PoS(ICRC2019)231 (energy-scale budget); Gesualdi et al., PoS(ICRC2021)473 (WHISP muon-scale
  summary); LHAASO, arXiv:2505.14447 (proton knee); ANTARES, IceCube, LIGO and Virgo, arXiv:1703.06298 (+-500 s
  window); DAMPE, Sci. Adv. 5 (2019) eaax3793, arXiv:1909.12860 (calorimetric unfolding); R. Nolty, Caltech thesis,
  arXiv:hep-ex/0201015 (Störmer cutoff and the east-west effect); ECSS-E-ST-10-04C annex B.8 via SPENVIS; SIDC and
  the Royal Observatory of Belgium (solar cycle 25 minimum and maximum).
- **Read 2026-11-29 for the instep wording** ([cosmic-ray spectrum](cosmic-ray-spectrum-and-composition.md)),
  metadata checked against arXiv, INSPIRE and doi.org the same day: A. Aab et al. (Pierre Auger), "Features of the
  energy spectrum of cosmic rays above 2.5x10^18 eV using the Pierre Auger Observatory", Phys. Rev. Lett. 125 (2020)
  121106, DOI 10.1103/PhysRevLett.125.121106, arXiv:2008.06488 (fit indices and break energies, p. 6); A. Aab et al.
  (Pierre Auger), "Measurement of the cosmic-ray energy spectrum above 2.5x10^18 eV using the Pierre Auger
  Observatory", Phys. Rev. D 102 (2020) 062005, DOI 10.1103/PhysRevD.102.062005, arXiv:2008.06486 (Table III, p. 14);
  A. Abdul Halim et al. (Pierre Auger), "Energy spectrum of ultrahigh-energy cosmic rays across declinations -90 deg
  to +44.8 deg as measured at the Pierre Auger Observatory", Phys. Rev. Lett. 135 (2025) 241002, DOI
  10.1103/p4l5-hxlf, arXiv:2506.11688 (instep at 5.5 sigma, sec. IV; the PDG 2026 cosmic-ray review's ref. [167]).
<!-- /example -->

## Simulation and reconstruction ([event reconstruction](event-reconstruction.md), [detector simulation](detector-simulation.md))

- S. Agostinelli et al. (GEANT4), "GEANT4: a simulation toolkit", Nucl. Instrum.
  Methods A506 (2003) 250-303, DOI 10.1016/S0168-9002(03)01368-8. Documentation: <https://geant4.web.cern.ch/support/user_documentation>
  (Physics Reference Manual for physics lists, production cuts, model validity ranges).

**Reconstruction methods** (cited in [tracking and vertexing](tracking-and-vertexing.md), [calorimetry](calorimetry-ecal-hcal.md),
[noble liquid neutrino and rare event detectors](noble-liquid-neutrino-and-rare-event-detectors.md),
[photon likelihood reconstruction](photon-likelihood-reconstruction.md),
[gaseous and specialized tracking technologies](gaseous-and-specialized-tracking-technologies.md) and
[ground based detection arrays](ground-based-detection-arrays.md)). Each entry below was matched against the Crossref
record of its DOI (authors, title, venue, volume, pages, year) on 2026-10-30; as above, the annotation is the use made
here, not a re-reading of the work, and no performance number is taken from them.

<!-- example: source citations (experiments named as the source of a general method) -->
- W. Adam, R. Frühwirth, A. Strandlie and T. Todorov, "Reconstruction of electrons with the Gaussian-sum filter in the
  CMS tracker at the LHC", J. Phys. G 31 (2005) N9-N20, DOI 10.1088/0954-3899/31/9/N01. Gaussian-sum filter. Read
  2026-11-17 and 2026-11-22 as the CHEP03 proceedings (arXiv:physics/0306087v1, eConf C0303241), not the journal
  version, secs. 1-5, pp. 1-5: state as a Gaussian mixture, Bethe-Heitler mixture approximation, component reduction,
  mean versus mode, error quality ([track fit extensions and material mapping](track-fit-extensions-and-material-mapping.md)).
- R. Frühwirth, W. Waltenberger and P. Vanlaer, "Adaptive vertex fitting", J. Phys. G 34 (2007) N343-N356,
  DOI 10.1088/0954-3899/34/12/N01. Adaptive (annealed) vertex fit. Read 2026-11-17 and 2026-11-22 as CMS NOTE
  2007/008 from INSPIRE (record 753449; the journal version is paywalled). Authors as the note lists them;
  the journal's DOI metadata (Crossref, checked 2026-11-30) lists W. Waltenberger, R. Frühwirth and P. Vanlaer. Abstract and sec. 2, eqs. 4-9, pp. 1-3:
  annealed track weights, temperature and cut-off ([track fit extensions and material mapping](track-fit-extensions-and-material-mapping.md)).
- C. Kleinwort, "General Broken Lines as advanced track fitting method", Nucl. Instrum. Methods A673 (2012) 107-110,
  DOI 10.1016/j.nima.2012.01.024 (arXiv:1201.4320v1 read). Broken-lines global fit.
- X. Ai et al., "A Common Tracking Software Project", Comput. Softw. Big Sci. 6 (2022) 8,
  DOI 10.1007/s41781-021-00078-8. Combinatorial Kalman filter track finding in a shared implementation. Read
  2026-11-17 and 2026-11-22 (arXiv:2106.13593v1), secs. 3.6.2, 3.7, 3.9 and 4.1, pp. 11-16: surface and volume
  material, Runge-Kutta-Nystroem propagation, Kalman filter, mapped versus full material along tracks ([track fit extensions and material mapping](track-fit-extensions-and-material-mapping.md)).
- T. C. Awes, F. E. Obenshain, F. Plasil, S. Saini et al., "A simple method of shower localization and identification
  in laterally segmented calorimeters", Nucl. Instrum. Methods A311 (1992) 130-138,
  DOI 10.1016/0168-9002(92)90858-2. Logarithmic position weighting.
- R. Acciarri et al. (MicroBooNE), "The Pandora multi-algorithm approach to automated pattern recognition of
  cosmic-ray muon and neutrino events in the MicroBooNE detector", Eur. Phys. J. C 78 (2018) 82,
  DOI 10.1140/epjc/s10052-017-5481-6. LArTPC view matching.
- X. Qian, C. Zhang, B. Viren and M. Diwan, "Three-dimensional imaging for large LArTPCs", J. Instrum. 13 (2018)
  P05032, DOI 10.1088/1748-0221/13/05/P05032. Tomographic LArTPC imaging.
- P. Abratenko et al. (MicroBooNE), "Determination of muon momentum in the MicroBooNE LArTPC using an improved model
  of multiple Coulomb scattering", J. Instrum. 12 (2017) P10010, DOI 10.1088/1748-0221/12/10/P10010. Momentum from
  multiple scattering.
- M. Jiang et al. (Super-Kamiokande), "Atmospheric neutrino oscillation analysis with improved event reconstruction
  in Super-Kamiokande IV", Prog. Theor. Exp. Phys. 2019 (2019) 053F01, DOI 10.1093/ptep/ptz015. Joint charge-time
  likelihood with multi-ring hypotheses.
- J. Ahrens et al. (AMANDA), "Muon track reconstruction and data selection techniques in AMANDA", Nucl. Instrum.
  Methods A524 (2004) 169-194, DOI 10.1016/j.nima.2004.01.065. First-guess line fit, photon arrival-time likelihood.
- M. G. Aartsen et al. (IceCube), "Energy reconstruction methods in the IceCube neutrino telescope", J. Instrum. 9
  (2014) P03009, DOI 10.1088/1748-0221/9/03/P03009. Tabulated light model, energy from the light along a track.
- R. D. Parsons and J. A. Hinton, "A Monte Carlo template based analysis for air-Cherenkov arrays", Astropart. Phys.
  56 (2014) 26-34, DOI 10.1016/j.astropartphys.2014.03.002. Pixel-likelihood image templates.
- The Pierre Auger Collaboration, "The Pierre Auger Cosmic Ray Observatory", Nucl. Instrum. Methods A798 (2015)
  172-213, DOI 10.1016/j.nima.2015.06.058. Surface and fluorescence reconstruction in a hybrid observatory.
- T. Huege, "Radio detection of cosmic ray air showers in the digital era", Phys. Rep. 620 (2016) 1-52,
  DOI 10.1016/j.physrep.2016.02.001. Radio emission and reconstruction (review).
- C. Glaser, M. Erdmann, J. R. Hörandel, T. Huege and J. Schulz, "Simulation of radiation energy release in air
  showers", J. Cosmol. Astropart. Phys. 09 (2016) 024, DOI 10.1088/1475-7516/2016/09/024. Radiation energy and its
  geomagnetic-angle and air-density corrections.
- S. Buitink et al., "Method for high precision reconstruction of air shower X_max using two-dimensional radio
  intensity profiles", Phys. Rev. D 90 (2014) 082003, DOI 10.1103/PhysRevD.90.082003. `X_max` from simulated radio
  footprints.
- S. Aiola et al., "Hybrid seeding: A standalone track reconstruction algorithm for scintillating fibre tracker at
  LHCb", Comput. Phys. Commun. 260 (2021) 107713, DOI 10.1016/j.cpc.2020.107713. Fibre-tracker track finding.
- L. Arrabito et al., "Track reconstruction in the emulsion-lead target of the OPERA experiment using the ESS
  microscope", J. Instrum. 2 (2007) P05004, DOI 10.1088/1748-0221/2/05/P05004. Emulsion base-track linking and film
  alignment.
- M. De Serio et al., "Momentum measurement by the angular method in the Emulsion Cloud Chamber", Nucl. Instrum.
  Methods A512 (2003) 539-545, DOI 10.1016/S0168-9002(03)02016-3. Momentum from multiple scattering in emulsion.
- D. M. Chernyak et al., "Rejection of randomly coinciding events in ZnMoO4 scintillating bolometers", Eur. Phys.
  J. C 74 (2014) 2913, DOI 10.1140/epjc/s10052-014-2913-4. Pileup rejection in bolometers.
- A. Broniatowski et al. (EDELWEISS), "A new high-background-rejection dark matter Ge cryogenic detector", Phys.
  Lett. B 681 (2009) 305-309, DOI 10.1016/j.physletb.2009.10.036. Surface-event rejection with interleaved electrodes
  (replaced 2026-11-13 after an INSPIRE lookup; read at `page` level).
- D. Budjáš, M. Barnabé Heider, O. Chkvorets, N. Khanbekov and S. Schönert, "Pulse shape discrimination studies with a
  Broad-Energy Germanium detector for signal identification and background suppression in the GERDA double beta
  decay experiment", J. Instrum. 4 (2009) P10007, DOI 10.1088/1748-0221/4/10/P10007. Germanium current-pulse
  discrimination.
<!-- /example -->

<!-- example: source citations (experiments named as the source of a general method) -->
**DIS kinematic reconstruction** (cited in [DIS kinematic reconstruction](dis-kinematic-reconstruction.md)). Each
entry was matched against the Crossref record of its DOI on 2026-11-12 and read at the level that page states
(its "Sources read" section).

- U. Bassler and G. Bernardi, "On the kinematic reconstruction of deep inelastic scattering at HERA", Nucl.
  Instrum. Methods A361 (1995) 197-208, DOI 10.1016/0168-9002(95)00173-5. Electron, hadron, mixed, double-angle,
  Sigma and e-Sigma methods.
- U. Bassler and G. Bernardi, "Structure function measurements and kinematic reconstruction at HERA", Nucl.
  Instrum. Methods A426 (1999) 583-598, DOI 10.1016/S0168-9002(99)00044-3. Method comparison, rescaled variants.
- M. Arratia, D. Britzger, O. Long and B. Nachman, "Reconstructing the kinematics of deep inelastic scattering
  with deep learning", Nucl. Instrum. Methods A1025 (2022) 166164, DOI 10.1016/j.nima.2021.166164. Learned
  reconstruction with QED-radiation inputs.
- R. Abdul Khalek et al., "Science Requirements and Detector Concepts for the Electron-Ion Collider: EIC Yellow
  Report", Nucl. Phys. A 1026 (2022) 122447, DOI 10.1016/j.nuclphysa.2022.122447. Sections 7.6.2, 8.1 and 8.2.3
  (methods, migration, radiative corrections), section 8.4.6 (crossing angle and beam effects).
<!-- /example -->

## Statistics, performance measurement, and uncertainties ([reconstruction performance and truth matching](reconstruction-performance-and-truth-matching.md), [performance metrics and residual diagnostics](performance-metrics-and-residual-diagnostics.md), [data mc validation and detector systematics](data-mc-validation-and-detector-systematics.md))

- G. Cowan, K. Cranmer, E. Gross and O. Vitells, "Asymptotic formulae for
  likelihood-based tests of new physics", Eur. Phys. J. C71 (2011) 1554, DOI 10.1140/epjc/s10052-011-1554-0,
  <https://arxiv.org/abs/1007.1727>. Profile likelihood, Asimov data.
- C. J. Clopper and E. S. Pearson, "The use of confidence or fiducial limits illustrated
  in the case of the binomial", Biometrika 26 (1934) 404-413, DOI 10.1093/biomet/26.4.404; L. D. Brown, T. T. Cai and
  A. DasGupta, "Interval estimation for a binomial proportion", Statist. Sci. 16 (2001)
  101-133, DOI 10.1214/ss/1009213286. Exact and alternative binomial intervals for efficiencies.
- J. E. Gaiser, "Charmonium spectroscopy from radiative decays of the J/psi and psi-prime", PhD thesis, Stanford
  University (1982), report SLAC-R-255, <https://www.slac.stanford.edu/pubs/slacreports/reports02/slac-r-255.pdf>,
  Appendix F.1. Early Crystal Ball line shape, eq. F-1 (read 2026-11-19 for
  [resolution shape models](resolution-shape-models.md)).
- S. Das, "A simple alternative to the Crystal Ball function", arXiv:1603.08591 (2016),
  <https://arxiv.org/abs/1603.08591>. Crystal Ball closed form, GaussExp and ExpGaussExp (read 2026-11-19).
- <!-- example: apparatus source --> C. Ligtenberg et al., "Performance of the GridPix detector quad", Nucl. Instrum. Methods A 956 (2020) 163331, DOI 10.1016/j.nima.2019.163331, arXiv:2001.01540v1 (read 2026-11-19/20). Gaussian plus a constant offset for test-beam residuals, background estimated with the telescope timing shifted by 1000 frames (sec. 5.8, Fig. 12). <!-- /example -->
- <!-- example: apparatus source --> M. Aehle et al., "Performance of the electromagnetic and hadronic prototype segments of the ALICE Forward Calorimeter", JINST 19 (2024) P07006, DOI 10.1088/1748-0221/19/07/P07006, arXiv:2311.07413v2 (read 2026-11-19/21). Resolution from FWHM/2.355 of the response with fit-range and line-shape systematics (sec. 6.3, PDF pp. 48-49). <!-- /example -->

## Not listed here

Specific technical design reports, performance papers, and calibration notes of named
experiments are omitted on purpose: any detector-specific number in downstream work must
be sourced from the relevant apparatus's own documentation. Nuclear emulsions, forward
proton detectors, neutron detectors, beam and luminosity monitors, polarimeters, and
cryogenic bolometers are treated at the principle level in this study and are covered by
the general textbooks and PDG reviews above; add primary sources when a downstream
analysis relies on a specific device. Source-scoped method pages list their own sources read.

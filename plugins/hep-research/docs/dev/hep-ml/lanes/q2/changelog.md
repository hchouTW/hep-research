- hep-ml: `assets/calibration.py` calibrates more than two classes and judges rare signals on the log-odds.
  - Files with columns `score_<class>`: `--method temperature` or `vector`, reliability of each class against the rest, prior
    changes (`--class-prior-change CLASS=R`) and cuts on p_i / (p_i + p_j) (`--working-point I/J=EFF`: cut from the fit sample,
    efficiencies with uncertainties from the evaluation sample). A vector fit that does not converge gives no map (exit 1).
  - New block `log_odds`: bias of the log-odds per bin and one common offset, with uncertainties, for events with weights of either
    sign; the verdict is `biased`, `compatible` or `inconclusive`, the last when the sample is too small.
  - **Changed results**: with a class fraction below 1 % (weighted, evaluation sample) `calibration.outcome` and
    `calibration.validation` rest on the log-odds and no longer on ECE, which vanishes with the prior; `validation.metric` says so,
    and `biased` and `inconclusive` are new outcomes. `--outcome-basis ece` gives the former outcome. Everything else in
    the output of present calls is unchanged, and calibration files keep their form.
  - **Now refused** (exit 2): an id column without one id per event. Damaged files that ended in a traceback give exit 2 as well.

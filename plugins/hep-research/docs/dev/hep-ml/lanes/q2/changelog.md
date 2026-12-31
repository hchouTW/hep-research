- hep-ml: `assets/calibration.py` calibrates more than two classes and judges rare signals on the log-odds.
  - Files with columns `score_<class>`: `--method temperature` or `vector`, reliability of each class against the rest, prior
    changes (`--class-prior-change CLASS=R`) and cuts on p_i / (p_i + p_j) (`--working-point I/J=EFF`: cut from the fit sample,
    efficiencies with uncertainties from the evaluation sample). A vector fit that does not converge gives no map (exit 1).
  - New block `log_odds`: bias of the log-odds per bin and one common offset, with uncertainties, for events with weights of either
    sign. The verdict is `biased`, `compatible` or `inconclusive`. A bin or offset is judged only when enough events carry it, which a
    rare signal with good separation often lacks; `compatible` needs at least two bins and the power to find a common factor of 1.25
    and a factor of 2 in every bin, and the output names the largest error that could have been missed.
  - With `--output-semantics density-ratio` and more than two classes, ln(p_i / p_j) is tested for every pair. `--group-col` names
    correlated events; repeated ids are reported and taken as groups.
  - **Changed results**: with a class fraction below 1 % (weighted, evaluation sample) `calibration.outcome` and
    `calibration.validation` rest on a paired test of the log-loss on the evaluation events and no longer on ECE, which vanishes with
    the prior; `validation.metric` says so, and `biased` and `inconclusive` are new outcomes. With 1,000 signal events a common error
    of the odds by 1.25 is called `improved` in about half of the cases, one by 1.5 nearly always. A class that gets worse makes the
    outcome `worse` whatever the others gain. `--outcome-basis ece` gives the former outcome. The other fields of present calls are
    unchanged, and calibration files keep their form.
  - New field `verdict`. A call with more than two classes or a new option whose verdict is `inconclusive` gives `status: incomplete`
    and exit 3, with the map in the output, written, not shown to be right; a two-class call without a new option keeps
    exit 0 and warns on stderr. With platt, isotonic and vector, `map_warnings` and stderr say when the fit sample does not determine the map (`fit_sample_terms` below 25, as for
    rare signals with good separation), with a temperature when it may not, and with every method when the map brings a bias in:
    keep the uncorrected scores then, or with a prior change given the scores with that change applied, without the fitted map.
  - **Now refused** (exit 2): an id column without one id per event. Damaged files that ended in a traceback give exit 2 as well.

# Text of the CHANGELOG entry (join JN-2)

- hep-ml: `score_systematics.py` is tested with real scores of `apply_bdt.py` (cross-trained BDT) and `inference.py` (network with two and three
  classes): contents against predictions of the saved models, refusals, and the strength of an injected signal with a moved energy scale.
- hep-ml: `score_systematics.py` with nominal files that use the same ids in several samples: events that enter and leave the selection
  give a warning with their number, and no refusal as a changed label, when one of the two samples is in `acts_on`. With unique ids such a
  change is refused as before, but no longer when neither of its two samples is in `acts_on`.
- hep-ml: `score_systematics.py` warns when the full domain model checked no event of a file (`domain.full_model.checked` = 0).
- `examples/analysis-to-paper/run.py --with-bdt` applies the BDT to simulated events that it was not trained on and writes templates of its
  score with a moved background scale to `bdt_templates/`. The default run is unchanged.

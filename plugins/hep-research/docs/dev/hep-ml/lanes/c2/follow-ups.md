# Follow-ups of lane C2

- **F2 with C1 (JN-7): sentinels in single precision.** `bdt_inputs.read_events` replaces a sentinel by exact comparison, so `-999.9` stored
  as float32 is trained as a number, unlike the rule of I7. When F2 reads features as float32 the comparison changes by itself. The
  trainer and `apply_bdt.py` (`_rounded_sentinel`, which refuses such a value outside the training range) must change together;
  `rounded_sentinels` of this lane is then empty and can go.
- `check_surrogate_domain.DomainModel`: (1, done by FIX-9) features in small units are dropped as directions without variance (relative limit 1e-10 of the
  largest variance) and hardly checked; (2) discrete features can put many events exactly on a threshold, and rounding then
  decides; (3) an IndexError when all held-out rows belong to one group; (4) with a feature c = a + b or a - b, mean over spread 100 or more, and a table in
  double precision, it flags 20% to 99% of the usual events when these come in single precision (`domain_power.py`).
  `bdt_records.fit_domain_model` avoids all four; the networks
  (`training_data.domain_record`), `train_emulator.py` and the script itself do not. The first one also affects `assets/inference.py`.
- `apply_bdt.py` could show `flagged_fraction` of the domain model beside `domain.full_model`, in place of "1%", and the reasons of
  `domain_not_modelled` for events without a check.
- An event-number column in single precision merges numbers above 2^24; the trainer does not notice. `bdt_folds.py` would be the place.

# Columns that name an event or a group, and the types they can have

Rule: such a column gives exactly the text that the training used. A name that is a number, but no text of the training manifest, is
compared by value with the training numbers of its column, and the run is rejected (exit 2, nothing written) when they agree. It is not a
list of spellings. The tolerances and their derivation are in card.md, "Tolerances of the comparison of names". Tests:

- `test_every_stored_type_gives_the_training_fold_or_is_refused`: the training sample itself, with its group, event number and id in every type.
- `test_random_forms_of_training_groups_get_their_fold_or_are_refused`: random groups in 70 stored forms; `HEPML_NAME_ROUNDS` and
  `HEPML_NAME_SEED` set the size and the seed. The number of cases is in state.yaml.

| Column | Enters | Compared with |
| --- | --- | --- |
| event-number columns | the fold (`event number mod K`, `sha256(event key) mod K`, fallback of the method `manifest`), the lookup of training events | keys of the manifest (folds by formula), or its ids when they are event keys |
| group columns | the group hash, the lookup of the group's fold | groups of the manifest |
| id | the lookup of training events | ids of the manifest, unless they are recorded as row numbers |

Features, kept columns and an id that is only written to the output enter no hash and no comparison; such an id is still held to the rule.

| Stored type | Whole numbers | Fractions |
| --- | --- | --- |
| signed and unsigned integers | accepted: exact text | - |
| float64 | accepted below 2^53, rejected from there on | accepted: the same text as the shortest decimal form |
| float32, float16 | accepted below 2^24 and 2^11, rejected from there on; rejected when a fraction of the training rounds to the value | accepted only when every value of the column is a text of the manifest (the training read the same type), otherwise rejected |
| longer than float64 | rejected | rejected |
| flags (bool) | rejected | - |
| text, also with spaces around it | accepted | accepted |
| text `5.0` for 5 | accepted: the zero fraction is dropped, as in training | - |
| the same number written otherwise (`007`, `+5`, `0.150`, `15e-2`) | rejected when it is a training number; in an integer event-number column always | rejected when it is a training number |
| a number near a training fraction (noise of a grid, 7 or more digits, a round trip through float32 or float16) | rejected: 1e-6 relative, or 1e-3 of the smallest training step | the same |
| infinity, NaN as text | rejected unless a training text | - |
| -0.0 | is `0`; the text `-0` is another spelling of `0` in a group or id | - |
| null, NaN | rejected (group; integer event number) or refused by the reader | - |
| text in another case | groups and ids follow `case_sensitive` of the manifest, event keys keep their case | - |

Limits:

- A form that has lost the value cannot be recognized by its name: 0.15 printed with one digit, or 0.123456789 with six, is a new group and
  gets another fold, although its events can be training events. The same holds for texts that are no numbers here (`0,15`, `0.15 GeV`). The statement of
  events in unknown groups (stderr and `unknown_groups`) shows it, and a compared id column refuses the training events.
- A shortened text can be another training text (1000.01 printed as 1000). Then only the number of training groups that occur, or an id, shows it. For
  the change to half precision the column is recognized, and rejected without an id column. A whole number that was rounded in single precision and
  stored as an integer is the name of another event; only a compared id shows it.
- A new group near a training number is rejected although it is real; the message says to give it a name that is no number. On a grid of 0.01 at 1,000
  this is the case for the half-precision values, one group in 50.
- Two samples with different spellings of one group that the training does not have get different folds.

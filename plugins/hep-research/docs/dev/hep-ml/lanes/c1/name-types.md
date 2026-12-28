# Columns that name an event or a group, and the types they can have

Rule: such a column gives exactly the text that the training used, otherwise the run is rejected (exit 2) and writes nothing. "The training
text" is what the training manifest holds. Test: `RuleTests.test_every_stored_type_gives_the_training_fold_or_is_refused` scores the training
sample itself with its group, event number and id in every type; in no accepted case is an event scored by a model that saw it.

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
| text in another spelling (`007`, `+5`, `0.150`, `15e-2`) | rejected when the manifest has the number in another spelling; in an integer event-number column always | the same |
| -0.0 | is `0`; the text `-0` is another spelling of `0` in a group or id | - |
| null, NaN | rejected (group; integer event number) or refused by the reader | - |
| text in another case | groups and ids follow `case_sensitive` of the manifest, event keys keep their case | - |

Limits: a new spelling of a name that the manifest does not hold is not an error for this tool, because no training event can be behind it,
but two samples with different spellings of one new group get different folds. Texts that are no numbers are compared as they are.

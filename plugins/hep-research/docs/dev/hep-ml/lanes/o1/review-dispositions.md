# Review of lane O1: what was done

## Round 1

On commit b39fb2566: 0 critical, 4 major, 7 minor. The card has the added rows and rules. The new tests fail on the script and the
reader before.

| Finding | Done | Test or study |
| --- | --- | --- |
| M1 declared values in float32 | One rule, `matches`: s or float32(s), for `--missing-values` and `--real-values`; nines are also tested in the shortest form of the float32 value; `declared_without_rows` lists a declaration that matches nothing | `test_values_in_single_precision`, `test_a_declaration_that_matches_no_row` (S4) |
| M2 permuted labels and copies | Help, page and closed form: q is the share of rows whose own event (same id) is in the training folds; the check `keys` names the same events; copies under other ids are not seen. Exact ones are found by `duplicates`, others are named under "Not covered" | `test_events_on_both_sides_of_a_fold`; L3b: AUC 0.4999, `duplicates` 40 of 40, shifted by 1e-9 0 of 40 |
| M3 separation without order | New number `separation` per feature and finding `separates-without-order`; rule, limit and chance bound as in the card | Five tests; L7 (0 of 300 tables with 8 features), L8 (0 of 100 at an optimum of 0.985, 100 of 100 at 0.995), L9 (100 of 100 each), L10; 1,000,000 rows x 20 features: 7.8 s for the check `features`, 35 s for all checks |
| M4 a check that compared nothing | (a) tests that did not run count, also when the source check is reported only; (b) a requested comparison (`--source-column`) with one source for a class and process is incomplete; (c) more than 1% of rows without a split is incomplete, the share is reported; (d) a class without weight is incomplete, and so is `constant` for a class with fewer than 10 rows. `not_in_verdict` shows what is reported only | `test_source_without_a_process_is_reported_only`, `test_one_file_per_process`, `test_split_manifest`, `test_a_class_without_weight_or_rows` (P1) |
| m1 flags in unsigned types | No range test for flags | `test_flags_in_every_type`, `test_values_as_stored` |
| m2 help on usual defaults | Help: nines and type limits count from two rows on | - |
| m3 false alarms | Three rules (charge, codes, ratios of counts), see the card. What stays is on the page beside `--real-values` | `test_codes_and_ratios`; S5 0 of 360 tables, S6 1 of 60 and 1 of 300 |
| m4 accept a strong feature | `--accept-features`; listed with its numbers in `accepted_features` | `test_accepted_feature` |
| m5 small ROOT chunks | Unpacked baskets are kept between chunks: 1,000,000 rows x 5 columns in chunks of 1,000 take 1.5 s instead of 29.8 s | `test_small_chunks_unpack_a_basket_once` |
| m6 NUL in text | Refused with the column name (`as_stored`, and `read_cells` of Parquet and ROOT) | `test_text_with_a_nul_character` (three formats) |
| m7 list column as id | Refused with file and column | `test_a_list_is_no_key` |

- S6 failed in its first run (5 of 60 tables, limit 5%). The rule was changed, the limit was not; see the note in the card.
- What the new rules lose: -1 beside whole numbers that have 1 but no 0, a far positive default among fewer than 50 repeated values that are no
  counts, and five or more defaults of similar weight in one feature. The first two are on the page.
- The clean sample "one file per process" (L2) now gives three input files and does not ask for the comparison of files, since a request
  that compares nothing has exit 3 by M4.
- Take-in of O2: one expectation of its test changed (an index column without a name gives no warning). Its refusal of `.txt` with
  `--mode hash` comes from `make_grouped_splits.py` itself, not from the reader, and still holds.

## Round 2

On commit 0b23935fb: 0 critical, 1 major, 5 minor. The rows S7, S8 and L11 and their limits are in the card since before their first run; all were met
in it. Where a row of the table above says something else, this one holds.

| Finding | Done | Test or study |
| --- | --- | --- |
| R2-M1 defaults let through in silence | The comparison with the fifth strongest value is gone. A spike is held back only in a feature with 5 or more weak spikes. Every value a rule lets through is in `values_to_check` with share, reason and declaration, and the verdict is then `values-to-check` (exit 0) | `test_several_codes`, `test_values_let_through_are_listed`, `test_codes_and_ratios`; S7: 1 to 8 codes all found in 100 of 100 tables in each of 64 settings; -1 in a count from 1 on, 0 in a ratio and a value in many whole numbers listed in 100 of 100, never a finding |
| R2-m1 rates of ratios | Page: the measured numbers. No finding in any of 100 tables in each of 18 settings; a listed value in 42% to 100% at 20,000 rows | S8 |
| R2-m2 chance bound for `implausibly-strong` | Same bound, factor 2 for the directions; groups of one class, or nearly, count once by the intraclass correlation of the class | `test_a_strong_run_offset_that_chance_can_give`; L11: no finding in 800 tables; a label copy is named, not found, with up to 10 groups per class |
| R2-m3 permuted labels on a sample | `sampled` with both numbers of rows; help and page | `test_large_tables_are_thinned_by_events` |
| R2-m4 accepted feature that is missing | The name covers its value, separation and missing flag | `test_accepted_feature` |
| R2-m5 process with one file | Named in `not_in_verdict`; exit 0 if another class and process was compared, otherwise `not-run` | `test_one_file_per_process` |

- The reader is unchanged. All toy rows and the timing were run again.
- A charge in {-1, 1} is always listed. Declare it once with `--real-values charge=-1`.

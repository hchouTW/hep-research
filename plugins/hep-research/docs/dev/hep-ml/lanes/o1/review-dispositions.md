# Review of lane O1: what was done

Round 1, on commit b39fb2566: 0 critical, 4 major, 7 minor. The card has the added rows and rules. The new tests fail on the script and the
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

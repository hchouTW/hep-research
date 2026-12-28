# Dispositions of the reviews of lane F1

## Round 1 (commit a93ee4d1b: 0 critical, 1 major, 1 minor)

- **F1-1, fixed.** A cell that holds every event and still has a negative sum counts as unresolved on the block route too. Cause: with at most
  68 events the list holds all of them, and "size n + 1" passed a cap above n. `test_small_samples_with_every_cap` compares weights and the
  whole report with the earlier function for 1 to 69 events and every `max_cell` from -1 to n + 3, 200 and none, on both routes; it fails on
  a93ee4d1b. The first tests used `max_cell` above n only with samples of 700 events and more.
- **F1-2, fixed.** No list is used if the square of a norm overflows. `test_coordinates_whose_squares_overflow` fails on a93ee4d1b.
- Both faults are now broken variants of the study (15 in all).
- The changelog text gives the range of the gain and says that the earlier function used one core.

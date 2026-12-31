# Words for files that this unit does not own

- `docs/dev/hep-ml/interfaces.md`, I1: `table_reader.varying(values)`: for every column whether its values differ by more than 1e-14 of their size (integers: at all; a range below 1e-150: no). One rule for constant columns; do not ask whether a standard deviation is above 0.
- `docs/dev/hep-ml/interfaces.md`, I6: for `comparison_kind` "seed-scores", `minimum_detectable_effect` belongs to `level`, as it did for "per-event".
- `docs/dev/hep-ml/follow-ups.md`, older fault 7: "Repaired by fix-12 (SEED-DETECTABLE-EFFECT-LEVEL)".

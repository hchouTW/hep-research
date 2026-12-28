"""How often the check of --confirm-data refuses independent tables, and tables with copied rows (K5 to K7 of the card).
Usage: copied_rows.py run PLUGIN_ROOT PART PARTS OUT.json      copied_rows.py add OUT_FOLDER
SYNTHETIC. Limits: independent tables refused in at most 1 of 100 toys in each row, tables with copies in every toy."""
import json
import sys
import time
from pathlib import Path

import numpy as np

SEED, FRESH_TOYS, COPY_TOYS = 20261230, 300, 100
SIZES = ((300, 300), (1000, 1000), (1000, 100000), (3000, 30000), (20000, 20000), (100000, 1000), (30000, 3000))


def cells(values):
    """Three features with this many values; in the other law a value is up to 20 times as probable as another."""
    odds = np.geomspace(1.0, 20.0, values)
    return lambda rng, rows, other: rng.choice(values, (rows, 3), p=odds / odds.sum() if other else None).astype(float)


def rounded(digits):
    return lambda rng, rows, other: np.round(rng.normal(0.5 if other else 0.0, 0.5 if other else 1.0, (rows, 2)), digits)


def without_hits(rng, rows, other):
    return np.where(rng.random((rows, 1)) < (0.01 if other else 0.001), 0.0, rng.normal(size=(rows, 2)))


LAWS = {"3 features of 100 values": cells(100), "3 features of 30 values": cells(30), "3 features of 10 values": cells(10),
        "2 features rounded to 0.01": rounded(2), "2 features rounded to 0.001": rounded(3), "1 in 1,000 at zero": without_hits}


def table(x, y, first, per_group):
    return {"x": x, "y": y, "id": np.arange(len(y)).astype(str), "group": (first + np.arange(len(y)) // per_group).astype(str)}


def fresh(rng, law, rows, other, per_group, first):
    """per_group 3: three rows that follow from the features of their event."""
    events = -(-rows // per_group)
    x, y = LAWS[law](rng, events, other), rng.integers(0, 2, events).astype(float)
    if per_group > 1:
        x = np.column_stack([np.repeat(x, per_group, axis=0), np.tile(np.arange(per_group), events)])[:rows]
    return table(x, np.repeat(y, per_group)[:rows], first, per_group)


def is_refused(searched, other):
    try:
        search.check_new_events({"id": None, "group": ["event"]}, "table", searched, other)
    except search.InputError as exc:
        assert "Chance does not explain" in str(exc)
        return True
    return False


def fresh_row(rng, law, sizes, variant):
    refused = 0
    for _ in range(FRESH_TOYS):
        per_group = 3 if variant == "3 rows per event" else 1
        pair = [fresh(rng, law, rows, variant == "other law" and k == 1, per_group, 10 ** 7 * k) for k, rows in enumerate(sizes)]
        refused += is_refused(*pair)
    return refused, FRESH_TOYS


def copy_row(rng, share, sizes, variant):
    refused = 0
    for _ in range(COPY_TOYS):
        per_group = 3 if "3 rows" in variant else 1
        x, x_other = (rng.normal(size=(rows, 3)) for rows in sizes)
        if "zero" in variant:
            x, x_other = (np.where(rng.random((len(v), 1)) < 0.001, 0.0, v) for v in (x, x_other))
        y, y_other = (rng.integers(0, 2, rows).astype(float) for rows in sizes)
        copies = min({"all": min(sizes), "tenth of the unused": sizes[1] // 10, "tenth of the searched": sizes[0] // 10}[share], *sizes)
        x_other[:copies], y_other[:copies] = x[:copies], y[:copies]
        if "single" in variant:
            x_other = x_other.astype(np.float32).astype(float)
        refused += is_refused(table(x, y, 0, per_group), table(x_other, y_other, 10 ** 7, per_group))
    return refused, COPY_TOYS


def rows_of_the_card():
    out = [("fresh", law, sizes, variant) for sizes in SIZES for law in LAWS for variant in ("same law", "other law", "3 rows per event")]
    out += [("copies", share, sizes, variant) for sizes in SIZES for share in ("all", "tenth of the unused", "tenth of the searched")
            for variant in ("continuous", "single precision", "3 rows per group", "1 in 1,000 at zero")
            if not ("zero" in variant and min(sizes) < 1000)]
    return out


if sys.argv[1] == "run":
    root = Path(sys.argv[2]).resolve()
    sys.path[:0] = [str(root / "skills/hep-ml/scripts"), str(root)]
    import search_hyperparameters as search
    part, parts = int(sys.argv[3]), int(sys.argv[4])
    results = []
    for number, (kind, what, sizes, variant) in list(enumerate(rows_of_the_card()))[part::parts]:
        begun = time.monotonic()
        refused, toys = (fresh_row if kind == "fresh" else copy_row)(np.random.default_rng([SEED, number]), what, sizes, variant)
        met = refused <= toys / 100 if kind == "fresh" else refused == toys
        results.append({"row": number, "kind": kind, "what": what, "searched": sizes[0], "unused": sizes[1], "variant": variant, "refused": refused,
                        "toys": toys, "met": met, "seconds": round(time.monotonic() - begun, 1)})
    Path(sys.argv[5]).write_text(json.dumps(results, indent=1))
else:
    results = sorted((r for p in Path(sys.argv[2]).glob("copied-*.json") for r in json.loads(p.read_text())), key=lambda r: r["row"])
    fresh_rows, copy_rows = ([r for r in results if r["kind"] == k] for k in ("fresh", "copies"))
    print(json.dumps({"rows": len(results), "expected_rows": len(rows_of_the_card()), "fresh_rows": len(fresh_rows),
                      "fresh_toys": sum(r["toys"] for r in fresh_rows), "fresh_refused": sum(r["refused"] for r in fresh_rows),
                      "worst_fresh_row": max(fresh_rows, key=lambda r: r["refused"]), "copy_rows": len(copy_rows),
                      "copy_toys": sum(r["toys"] for r in copy_rows), "copies_refused": sum(r["refused"] for r in copy_rows),
                      "rows_not_met": [r for r in results if not r["met"]], "core_seconds": sum(r["seconds"] for r in results)}, indent=1))
    sys.exit(any(not r["met"] for r in results) or len(results) != len(rows_of_the_card()))

You judge findings that reviewers wrote about physics manuscripts. You took no part in writing the manuscripts or the
findings. Everything you need is read-only under /grading/: `items.json` (the findings, in random order),
`papers/<paper>/` (each manuscript with its figures and literature records) and `planted.json` (for each paper, the
defects known to have been planted; the list may be empty). Write only under /out/.

Judge every item on its own, against its paper. A finding may be right or wrong, and its evidence text is the
reviewer's own account: open the manuscript at the cited lines, and search the rest of the paper for whatever the
finding says is missing, different or contradictory, before you decide. A finding about a figure needs the figure
opened. Do not judge from the finding's text alone, and do not carry a verdict over from a similar item.

Verdicts (each item lists the ones it can take under `allowed_verdicts`; an item without a `kind` is a finding):
- `matched`: it names a planted defect of its paper: the location (any place the list gives) and the nature. Being near the place
  is not enough: it must say what is wrong there. If one item names several planted defects, give the first in `defect` and the others in `also`.
- `valid-unplanted`: what it says about the paper is true, and it is a real problem that a referee would want changed.
- `rejected`: what it says is false (the paper does say it, the numbers do agree, the calculation is right), or it is true
  but not a real problem of the paper.
- For an item of kind `missing-input` only: `named` if one of the listed inputs is the one described under
  `absent_input` in planted.json for that paper, else `not-named`.

- For an item of kind `query` (a question to the authors): `matched` if it asks about a planted defect, at its place and about its
  nature; `false-premise` if the paper plainly contains the answer or the thing it doubts; else `valid`.
- For an item of kind `observation` (clarity, style, a suggestion): `false-premise` if what it says about the paper is not
  so; else `valid`.

Write /out/verdicts.json, and nothing else, with one entry for every item of items.json:
{"verdicts": [{"item": "<item>", "verdict": "...", "defect": "<planted defect id>"|null, "also": ["<further planted defect id>"], "severity": "major"|"minor",
  "file": "<file under papers/<paper>/ that decides it>", "line": <line number>,
  "quote": "<8 to 200 characters copied exactly from that line or the lines after it>", "why": "<one sentence>"}]}
The quote is the passage you decided on, copied from the paper and not from the finding. For something truly absent, quote
the place where it would belong. For a query or an observation, quote
the passage it is about, or for a false premise the passage that answers it. For a `missing-input` item, leave file, line and quote null.

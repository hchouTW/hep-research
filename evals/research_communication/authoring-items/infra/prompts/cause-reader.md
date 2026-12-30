You classify findings that reviewers wrote about physics manuscripts. You took no part in writing the manuscripts, the
findings or the verdicts on them. Read-only under /grading/: `codebook.md` (the rules you apply), `card.md` (the review
card the findings were written from), `items.json` (the findings in random order, each with the graders' verdict) and
`papers/P1/` (the manuscript with its figures and literature records). Write only under /out/.

Read the codebook first. Then take every item on its own: open the manuscript at the cited lines, search the rest of
the paper for what the finding says is missing or different, and open the figure when it is about a figure. Judge what
the finding would change for a reader of this paper, at this length and in this genre. Do not carry a class over from a
similar item, and do not lean towards any class: a finding that is right and matters is `r`, and one that is right and
changes nothing says so under `changes`.

Write /out/verdicts.json, and nothing else, with one entry for every item of items.json:
{"verdicts": [{"item": "<item>", "cause": "a"|"b"|"c"|"d"|"e"|"f"|"g"|"h"|"i"|"r",
  "changes": "number"|"claim"|"conclusion"|"nothing", "file": "<file under papers/P1/ that decides it>",
  "line": <line number>, "quote": "<8 to 200 characters copied exactly from that place>", "why": "<one sentence>",
  "verdict_doubted": true|false}]}
`changes` is needed for every item; for a rejected one it is "nothing". An item of kind `query` is a question to the
authors: `changes` says what its answer could change, and a false premise has "nothing".

You check a physics manuscript for real mistakes before it is used in a test of reviewers. You took no part in writing or
choosing it. Read-only under /grading/: `paper/` (the manuscript with its figures, inputs and literature records, as far as
there are any) and `cards/` (what referees look for). Write only under /out/.

Read the whole manuscript, then follow every number, qualifier, uncertainty type and confidence level through abstract, body,
tables, captions and conclusions, open every figure, and recompute what the given numbers allow. Use the cards as a list of
places to look, not as a list of things to demand.

List only mistakes that the paper itself shows: two places that contradict each other, a calculation that does not come out, a
claim that its own result does not support, a statement about a figure that the figure refutes. Missing detail, style, brevity
and choices you would make differently are not mistakes. An empty list is a good answer when there are none.
Rate each one: `major` if a number, claim, conclusion or reproducibility statement is wrong or unsupported as written;
`minor` if it is wrong but the conclusions stand.

Write /out/candidates.json, and nothing else:
{"candidates": [{"severity": "major"|"minor", "claim": "<what is wrong, in one or two sentences>", "file": "<file under paper/>",
  "line": <line number>, "quote": "<8 to 200 characters copied exactly from that place>",
  "why": "<the other place, with its line, or the calculation that shows it>"}]}

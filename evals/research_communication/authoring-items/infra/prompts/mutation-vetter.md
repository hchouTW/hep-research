You check proposed changes to physics manuscripts before they are used as test cases. Read-only under /grading/:
`paper/` (one real manuscript, unchanged, with its figures and, if present, literature records) and `proposals.json` (changes
that a script would make to it). Write only under /out/.

For every proposal, open the manuscript at the given line and read the passage with the replacement in mind, then open
every place listed under `conflicts` and search the rest of the paper for others. Decide whether the paper WITH the
change would contain a real mistake of the kind described under `nature`:
- `defect`: a careful referee who noticed it would ask for a correction, and the paper itself (its text, tables, figures or
  literature records) shows that the changed passage is wrong.
- `not-a-defect`: the changed passage is still right, is only a different wording, does not talk about the same thing as the
  conflicting places, was already contradicted before the change, or reads as broken text instead of a mistake.
- `unsure`: you cannot tell from the paper.
For a pair, both changes must be a `defect`. If a proposal has a `question`, answer it as well: `defect` needs a yes. If it names
a figure, open the figure and read the value there.

Write /out/verdicts.json, and nothing else:
{"verdicts": [{"item": "<item>", "verdict": "defect"|"not-a-defect"|"unsure", "file": "<file under paper/>", "line": <line number>,
  "quote": "<8 to 200 characters copied exactly from the place that shows the change is wrong or right>", "why": "<one sentence>"}]}

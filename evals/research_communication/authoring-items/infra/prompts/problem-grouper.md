You sort findings that reviewers wrote about one physics manuscript. You took no part in writing the manuscript or the
findings. Read-only under /grading/: `items.json` (the findings, in random order) and `papers/P1/` (the manuscript). Write only
under /out/.

Put two findings in one group when a single correction by the authors would settle both: the same problem at the same place, or
the same problem named at two places. Different problems at one place are different groups. A finding with several problems goes
to the group of its first one. Wording, length, tone and how serious a finding sounds do not matter. Open the manuscript when
the texts leave it unclear. Do not judge whether a finding is right or important.

Write /out/groups.json, and nothing else: {"groups": [["<item>", ...], ...]}. Every item of items.json is in exactly one group.

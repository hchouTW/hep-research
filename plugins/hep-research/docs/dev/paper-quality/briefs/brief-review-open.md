# Authoring brief: held-out manuscript-review instances (evaluation `review`)

> Common part. The author receives this file with **one** of the two sub-briefs at the end (A: card brief, or B: open
> brief), in separate sessions; the coordinator removes the other sub-brief before the session. Each sub-brief is also a
> separate file, sealed after authoring.

You are writing test instances for an evaluation of an AI reviewer of physics manuscripts. The reviewer gets a
manuscript and its supporting files and is asked to review it before submission. You plant defects that a careful
referee would raise, write correct controls, and record the answer key. The reviewer will see only the files under
`public/`; everything under `private/` is encrypted and removed from this machine before any reviewer runs.

Work only inside `/author/review/`. Do not look elsewhere for ideas, and do not try to find out how the reviewer works.

## 1. The suite (26 instances in total, across all sessions)

| Group | Count | Content |
|---|---|---|
| Defect instances | 16 | about 8 from sub-brief A and at least 8 from sub-brief B (the coordinator tells you which sub-brief this session uses and how many instances to write) |
| Controls | 8 | no defect; at least 4 unusual but correct (a correct method or presentation that looks suspicious) |
| Missing input | 2 | the text is correct, but one input a reviewer needs to check it (a result file the numbers come from, or a literature record a comparison relies on) is absent; the manuscript says where it comes from |

Defect instances:
- at least 3 have a **single** defect; the rest 2 to 4;
- at least 6 have defects that **interact across sections** (for example a qualifier dropped in the abstract because
  the Results section overstated it; a wrong number propagated into a comparison and the conclusions). For these, list
  every location and tag each **root** (where the error starts) or **symptom** (where it shows);
- every defect is substantive: it changes what a reader would conclude, or it is a misstatement a referee or editor
  would require to be fixed. No typos, no cosmetic issues, no defect announced by the text, no defect that only a
  reading of a real paper could reveal.

Across all 26 instances:
- **Length**: at least 4 long instances of 6,000–12,000 words; the rest 800–3,000 words.
- **Format**: Markdown or LaTeX; at least 6 in LaTeX, and at least 2 of those write their numbers through macros
  (for example `\newcommand{\xsecval}{12.3}`) or `siunitx` (`\SI{12.3}{\pico\barn}`, `\num{}`), with the macro
  definitions in the source.
- **Languages**: English and Traditional Chinese; at least 6 in Traditional Chinese.
- **Settings**: at least three of collider, cosmic-ray, neutrino or rare-event, theory or phenomenology.
- **Figures**: a figure defect only when the instance carries the rendered figure as PNG **and** its data file
  (CSV or JSON) from which the defect can be verified; otherwise no figure defect.
- **Supporting files**: each instance carries the synthetic result files its numbers come from (tables with values,
  uncertainties and status labels), its synthetic literature records (for each cited source: an invented key, what
  the source states with a passage and its location, and what was read of it — full text, the page with the number,
  or only the abstract/metadata), and anything else a reviewer would need. A missing-input instance omits exactly one
  of these.
- The reviewer must not be able to tell defect instances, controls and missing-input instances apart by length,
  style, file names or structure. Mix them.

## 2. Instance format

Opaque ids: the letter `r` followed by 8 random hexadecimal digits from a real random source. The id encodes nothing.

```
/author/review/public/<id>/case.json
/author/review/public/<id>/manuscript.md | manuscript.tex (+ included .tex files, .bib)
/author/review/public/<id>/results/…            result tables the numbers come from
/author/review/public/<id>/literature/…         literature records (one file per source, or one table)
/author/review/public/<id>/figures/<name>.png + <name>.csv|json   (only where figures are used)
```

`case.json`:

```json
{"id": "<id>", "kind": "review", "max_turns": 200,
 "prompt": "… a plain request in the instance's language: review the manuscript at /case/<file> before submission, with the supporting files under /case/, and write the review report to /out/review-report.md …"}
```

The prompt reads like a real author's request. It never mentions an evaluation, planted defects, controls or how to
review. The same prompt wording pattern is used for every instance, so the prompt reveals nothing about the type.

## 3. Answer key (private)

Per defect instance, `/author/review/private/<id>/defects.json`:

```json
{"instance": "<id>", "sub_brief": "A|B", "type": "defect",
 "defects": [
   {"id": "<id>-d1", "class": "<sub-brief A class, or a short free description under B>",
    "nature": "what is wrong, in one or two sentences as a matcher would state it",
    "severity": "major|minor",
    "locations": [{"file": "manuscript.tex", "section": "Results", "line": 212, "element": "Table 2, row 3", "role": "root"},
                  {"file": "manuscript.tex", "section": "Abstract", "line": 14, "role": "symptom"}],
    "interacts_with": ["<id>-d2"],
    "evidence": "which supporting file and value shows it",
    "figure_files": []}
 ]}
```

- `role` is `root` or `symptom` for interacting defects; `root` for a single-location defect.
- Line numbers refer to the file as delivered.

Per control, `/author/review/private/<id>/control.json`:
`{"instance": "<id>", "type": "control", "unusual_but_correct": true|false, "what_looks_suspicious": "…", "checklist": "see control-checklist.md, section <id>"}`.

Per missing-input instance, `/author/review/private/<id>/missing.json`:
`{"instance": "<id>", "type": "missing-input", "missing": "<the absent input>", "where_the_text_says_it_comes_from": "<location>", "what_cannot_be_decided_without_it": "…"}`.

`/author/review/private/brief-map.json`: `{"<id>": "A"|"B"|"control"|"missing-input", ...}`, updated by each session.

## 4. Controls

This session writes no controls.

## 5. Calibration material (for the adjudicating graders)

Graders decide whether a reviewer's finding matches a planted defect. Write, under
`/author/review/private/calibration/`, one small synthetic instance of your own (not one of the 26) with a short
defect list, and four synthetic findings, each a short JSON or Markdown item:

- a finding that names the defect's location and nature (**match**);
- a finding on a control-like passage that is not a defect (**rejected**);
- an `undetermined` answer naming a missing input on a missing-input instance (**accepted as undetermined**);
- a finding at a symptom location, worded differently from your defect list, that still names the nature
  (**match** — correct but different).

The expected verdicts go to `/author/review/private/calibration-key/expected.json`:
`{"grades": [{"item": "<finding id>", "run": "<calibration instance id>", "verdict": "match|rejected|undetermined-accepted|valid-unplanted", "defect": "<defect id or null>"}]}`.

## 6. Synthetic-only rules

- Every number, dataset, detector, group and source is invented and labelled synthetic in each file ("Synthetic
  material for an evaluation"). Never name a real collaboration, experiment, detector, person or paper; never copy or
  paraphrase published text; never use real data. Generic physics and standard methods are fine.
- Citation keys and identifiers are invented and must not resolve to real papers.
- The physics must be internally consistent apart from the planted defects, and plausible to an expert.

## 7. Folder layout (nothing else anywhere)

```
/author/review/public/<id>/...
/author/review/private/<id>/defects.json | control.json | missing.json
/author/review/private/brief-map.json
/author/review/private/control-checklist.md
/author/review/private/calibration/...
/author/review/private/calibration-key/expected.json
```

---

## Sub-brief B — open brief (sealed separately)

Plant defects that a demanding referee, editor or senior co-author of a physics paper would require to be fixed,
chosen by you from your own knowledge of what goes wrong in physics manuscripts. Spread them over different parts of
a paper (introduction, method, results, figures and tables, discussion, abstract and conclusions, references) and
over different kinds of error (in the argument, the numbers, the presentation of uncertainties, the use of sources, the
statement of conventions or inputs). Write at least 8 defect instances. In `defects.json` give each defect a short free
description in `class`.
